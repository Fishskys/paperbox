#!/usr/bin/env python3
"""Verify PostgreSQL task races and API startup in a disposable test schema.

Requires PAPERBOX_MIGRATION_TEST_DSN pointing to a separate empty test database.
Object storage, embeddings and search are fakes; no production data is used.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import sys
from threading import Barrier, Event
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import settings
from app.db.models import Base, IngestionJob, MetadataIndexUpdate, Paper, PaperChunk, PaperFile, new_uuid
from app.services import ingestion_service as ingest, metadata_index_sync, paper_service
from app.services.paper_tasks import PaperTaskConflict


@contextmanager
def database():
    dsn = os.environ.get("PAPERBOX_MIGRATION_TEST_DSN")
    if not dsn:
        raise RuntimeError("set PAPERBOX_MIGRATION_TEST_DSN to an empty test PostgreSQL database")
    engine = create_engine(dsn)
    schema = f"acceptance_task_safety_{uuid4().hex}"
    scoped = None
    try:
        with engine.connect() as connection:
            if set(inspect(connection).get_table_names(schema="public")) & set(Base.metadata.tables):
                raise RuntimeError("refusing an application database; use an empty test database")
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        url = make_url(dsn).update_query_dict({"options": f"-csearch_path={schema}"})
        config = Config(str(ROOT / "alembic.ini"))
        config.set_main_option("script_location", str(ROOT / "migrations"))
        config.set_main_option("version_table_schema", schema)
        config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%"))
        command.upgrade(config, "head")
        scoped = create_engine(url, connect_args={"connect_timeout": 5})
        yield sessionmaker(scoped, expire_on_commit=False, autoflush=False)
    finally:
        if scoped is not None:
            scoped.dispose()
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True, if_exists=True))
        engine.dispose()


def seed(factory):
    with factory() as session:
        paper = Paper(id=new_uuid(), title="Synthetic safety", fingerprint=new_uuid(), status="INDEXED", year=2026)
        record = PaperFile(id=new_uuid(), paper_id=paper.id, kind="original", bucket="synthetic",
            object_key=f"papers/{paper.id}/original.pdf", filename="original.pdf", sha256=uuid4().hex)
        session.add_all([paper, record])
        session.commit()
        return paper.id, record.id


def claim(factory, identifiers, barrier=None):
    with factory() as session:
        paper = session.get(Paper, identifiers[0])
        record = session.get(PaperFile, identifiers[1])
        if barrier:
            barrier.wait(timeout=5)
        try:
            job = ingest.prepare_reindex_job(session, paper, record)
            session.commit()
            return job.id
        except PaperTaskConflict:
            session.rollback()
            return "conflict"


def races(factory):
    identifiers = seed(factory)
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(claim, factory, identifiers, barrier) for _ in range(2)]
        results = [future.result(timeout=10) for future in futures]
    assert results.count("conflict") == 1, results
    with factory() as session:
        assert ingest.count_running_jobs(session, identifiers[0]) == 1

    # Registration holds the paper row before commit; deletion must observe the
    # newly committed active task before making any external call.
    identifiers = seed(factory)
    external = []
    with patch("app.search.opensearch.delete_by_paper_id", side_effect=lambda *a: external.append("index")):
        with factory() as admission, ThreadPoolExecutor(max_workers=1) as pool:
            ingest.prepare_reindex_job(admission, admission.get(Paper, identifiers[0]), admission.get(PaperFile, identifiers[1]))

            def delete_busy():
                with factory() as session:
                    try:
                        paper_service.purge_paper(session, session.get(Paper, identifiers[0]))
                    except PaperTaskConflict:
                        session.rollback()
                        return "conflict"
                return "deleted"

            deletion = pool.submit(delete_busy)
            admission.commit()
            assert deletion.result(timeout=10) == "conflict"
    assert external == []

    # Pause after figure invalidation, inside object deletion. The paper lock
    # must remain held until the final soft-delete commit.
    identifiers = seed(factory)
    entered, release, admitted = Event(), Event(), Event()

    def delete_objects(*args, **kwargs):
        entered.set()
        assert release.wait(timeout=5)
        return 0

    def delete_first():
        with factory() as session:
            paper_service.purge_paper(session, session.get(Paper, identifiers[0]))

    def waiting_claim():
        result = claim(factory, identifiers)
        admitted.set()
        return result

    with patch("app.search.opensearch.delete_by_paper_id", return_value=0), patch("app.services.object_storage.delete_prefix", side_effect=delete_objects):
        with ThreadPoolExecutor(max_workers=2) as pool:
            deletion = pool.submit(delete_first)
            try:
                assert entered.wait(timeout=5)
                admission = pool.submit(waiting_claim)
                assert not admitted.wait(timeout=0.25), "admission escaped the deletion transaction"
            finally:
                release.set()
            deletion.result(timeout=10)
            assert admission.result(timeout=10) == "conflict"
    print("PostgreSQL concurrent admission, registration/deletion race and deletion lock lifetime passed.")


def api_startup_and_flow(factory):
    from app.db import session as db
    from app.services import embedding_service, health_service, object_storage
    from app.search import opensearch
    from app.workers import cleanup_scheduler, housekeeping, metadata_sync, queue

    async def probes():
        with factory() as session:
            assert session.scalar(text("SELECT 1")) == 1
        return [health_service.ProbeResult(name="postgres", status=health_service.OK)]

    writes = []
    unavailable = {"index": False}

    def update(documents):
        if unavailable["index"]:
            raise OSError("synthetic index outage")
        writes.extend(documents)
        return {"updated": len(documents), "failed": 0}

    with ExitStack() as stack:
        for name, value in {"mcp_enabled": False, "auth_enabled": False, "health_probe_on_startup": False,
                            "paper_api_key": "", "paper_api_keys": "", "log_file": ""}.items():
            stack.enter_context(patch.object(settings, name, value))
        from app import main

        for module in (db, main, queue, metadata_sync):
            stack.enter_context(patch.object(module, "SessionLocal", factory))
        stack.enter_context(patch.object(embedding_service, "check_dimension_consistency", return_value=None))
        stack.enter_context(patch.object(health_service, "probe_all", probes))
        stack.enter_context(patch.object(housekeeping, "_housekeeping", housekeeping.Housekeeping(runner=housekeeping.GcReport)))
        stack.enter_context(patch.object(cleanup_scheduler, "_scheduler", housekeeping.Housekeeping(runner=cleanup_scheduler.CleanupPass)))
        stack.enter_context(patch.object(opensearch, "delete_by_paper_id", return_value=0))
        stack.enter_context(patch.object(object_storage, "delete_prefix", return_value=0))
        stack.enter_context(patch.object(opensearch, "bulk_update_documents", update))
        stack.enter_context(patch.object(queue, "submit", lambda session, job_id, kind: ingest.mark_queued(session, job_id)))

        def request_db():
            with factory() as session:
                yield session

        main.app.dependency_overrides[db.get_db] = request_db
        try:
            with TestClient(main.app) as client:
                health = client.get("/health")
                assert health.status_code == 200 and health.json()["degraded"] is False
                identifiers = seed(factory)
                first = client.post(f"/api/papers/{identifiers[0]}/reindex")
                assert first.status_code == 202, first.text
                assert client.post(f"/api/papers/{identifiers[0]}/reindex").status_code == 409
                assert client.delete(f"/api/papers/{identifiers[0]}").status_code == 409
                with factory() as session:
                    session.get(IngestionJob, first.json()["job_id"]).stage = "COMPLETED"
                    session.commit()
                assert client.delete(f"/api/papers/{identifiers[0]}").status_code == 204
                assert client.get(f"/api/papers/{identifiers[0]}").status_code == 404

                identifiers = seed(factory)
                with factory() as session:
                    session.add(PaperChunk(id=new_uuid(), paper_id=identifiers[0], chunk_index=0, text="synthetic body"))
                    session.commit()
                unavailable["index"] = True
                assert client.delete(f"/api/papers/{identifiers[0]}/metadata").status_code == 200
                with factory() as session:
                    assert session.get(MetadataIndexUpdate, identifiers[0]) is not None
                    assert session.get(Paper, identifiers[0]).year is None
                    unavailable["index"] = False
                    result = metadata_index_sync.flush_pending(session, paper_id=identifiers[0])
                    assert result["pending"] == 0
                assert writes[-1]["doc"]["year"] is None and writes[-1]["doc"]["authors"] == []
        finally:
            main.app.dependency_overrides.pop(db.get_db, None)
    print("Cold startup, health, REST conflicts/deletion and persisted metadata retry passed (external services stubbed).")


def main():
    with database() as factory:
        api_startup_and_flow(factory)
        races(factory)
    print("Acceptance passed; temporary PostgreSQL schema cleaned up.")


if __name__ == "__main__":
    main()