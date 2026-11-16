"""Paper admission and deletion share a durable active-task boundary."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.db.models import IngestionJob, Paper, PaperFile, new_uuid
from app.services import ingestion_service as ingest, paper_service
from app.workers import tasks
from tests.test_job_progress import stubbed_pipeline  # noqa: F401


def seed(session):
    paper = Paper(id=new_uuid(), title="Safety", fingerprint=f"sha256:{new_uuid()}", status="INDEXED")
    record = PaperFile(id=new_uuid(), paper_id=paper.id, kind="original", bucket="paperbox",
                       object_key=f"papers/{paper.id}/original.pdf", filename="original.pdf")
    session.add_all([paper, record])
    session.commit()
    return paper, record


def test_reindex_rejects_a_second_active_task(db_session):
    paper, record = seed(db_session)
    first = ingest.prepare_reindex_job(db_session, paper, record)
    db_session.commit()
    with pytest.raises(ValueError, match="active"):
        ingest.prepare_reindex_job(db_session, paper, record)
    assert list(db_session.scalars(select(IngestionJob.id))) == [first.id]


def test_reindex_accepts_another_paper_and_a_finished_predecessor(db_session):
    paper, record = seed(db_session)
    other, other_record = seed(db_session)
    first = ingest.prepare_reindex_job(db_session, paper, record)
    first.stage = "COMPLETED"
    db_session.commit()
    assert ingest.prepare_reindex_job(db_session, paper, record).id != first.id
    assert ingest.prepare_reindex_job(db_session, other, other_record).paper_id == other.id


def test_deleted_paper_cannot_be_reindexed_or_retried(db_session):
    paper, record = seed(db_session)
    failed = IngestionJob(id=new_uuid(), paper_id=paper.id, stage="FAILED", kind="reindex", payload={})
    db_session.add(failed)
    paper_service.soft_delete_paper(db_session, paper)
    db_session.commit()
    with pytest.raises(ValueError, match="deleted"):
        ingest.prepare_reindex_job(db_session, paper, record)
    with pytest.raises(ValueError, match="deleted"):
        ingest.prepare_retry(db_session, failed.id)


def test_retry_cannot_compete_with_a_new_reindex(db_session):
    paper, record = seed(db_session)
    failed = IngestionJob(id=new_uuid(), paper_id=paper.id, stage="FAILED", kind="reindex", payload={})
    db_session.add(failed)
    db_session.commit()
    ingest.prepare_reindex_job(db_session, paper, record)
    db_session.commit()
    with pytest.raises(ValueError, match="active"):
        ingest.prepare_retry(db_session, failed.id)
    assert failed.stage == "FAILED"


@pytest.mark.parametrize("stage", ["QUEUED", "PARSING", "EMBEDDING", "INDEXING"])
def test_delete_rejects_active_content_before_external_side_effects(db_session, monkeypatch, stage):
    paper, record = seed(db_session)
    db_session.add(IngestionJob(id=new_uuid(), paper_id=paper.id, kind="reindex", stage=stage, payload={}))
    db_session.commit()
    calls = []
    monkeypatch.setattr("app.search.opensearch.delete_by_paper_id", lambda *a, **k: calls.append("index") or 0)
    monkeypatch.setattr("app.services.object_storage.delete_prefix", lambda *a, **k: calls.append("objects") or 0)
    with pytest.raises(ValueError, match="active"):
        paper_service.purge_paper(db_session, paper)
    assert calls == []
    assert paper.deleted_at is None


@pytest.mark.usefixtures("stubbed_pipeline")
def test_pipeline_checks_deletion_before_publishing(session_factory, monkeypatch):
    with session_factory() as session:
        paper, record = seed(session)
        job = ingest.prepare_reindex_job(session, paper, record)
        session.commit()
        paper_id, job_id, object_key = paper.id, job.id, record.object_key
    writes = []
    monkeypatch.setattr(tasks.opensearch, "bulk_index_chunks", lambda *a, **k: writes.append(True) or {"failed": 0})

    def deleted_after_checkpoint(identifier, stage, progress):
        if stage == "INDEXING":
            with session_factory() as session:
                paper = session.get(Paper, paper_id)
                paper.deleted_at = datetime.now(timezone.utc)
                paper.status = "DELETED"
                session.commit()

    monkeypatch.setattr(tasks, "stage_commit_hook", deleted_after_checkpoint)
    with session_factory() as session, pytest.raises(ValueError, match="deleted"):
        tasks._run_pipeline(session, session.get(IngestionJob, job_id), session.get(Paper, paper_id), object_key, dedupe=False)
    assert writes == []
    with session_factory() as session:
        tasks._record_failure(session, job_id, ValueError("deleted"))
        assert session.get(Paper, paper_id).status == "DELETED"


def test_rest_reindex_and_delete_share_task_conflicts(session_factory, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api import papers
    from app.db.session import get_db
    from app.workers import queue

    local = FastAPI()
    local.include_router(papers.router)

    def database():
        with session_factory() as session:
            yield session

    local.dependency_overrides[get_db] = database
    monkeypatch.setattr(queue, "submit", lambda session, job_id, kind: ingest.mark_queued(session, job_id))
    monkeypatch.setattr("app.search.opensearch.delete_by_paper_id", lambda *a, **k: 0)
    monkeypatch.setattr("app.services.object_storage.delete_prefix", lambda *a, **k: 0)
    with session_factory() as session:
        paper, _ = seed(session)
        paper_id = paper.id
    with TestClient(local) as client:
        first = client.post(f"/api/papers/{paper_id}/reindex")
        assert first.status_code == 202
        assert client.post(f"/api/papers/{paper_id}/reindex").status_code == 409
        assert client.delete(f"/api/papers/{paper_id}").status_code == 409
        with session_factory() as session:
            session.get(IngestionJob, first.json()["job_id"]).stage = "COMPLETED"
            session.commit()
        assert client.delete(f"/api/papers/{paper_id}").status_code == 204


def test_maintenance_rechecks_admission_after_its_active_task_precheck(db_session, monkeypatch):
    from uuid import UUID, uuid4
    from app.schemas.maintenance import MaintenanceIn
    from app.services import maintenance_service
    from app.workers import queue

    monkeypatch.setattr(queue, "submit", lambda session, identifier, kind, priority=1: ingest.mark_queued(session, identifier))
    paper, record = seed(db_session)
    preview_body = MaintenanceIn(request_id=uuid4(), operation="reindex", paper_ids=[paper.id])
    preview = maintenance_service.submit(db_session, preview_body, actor="test")
    maintenance_service.execute(db_session, preview.id)
    apply = maintenance_service.submit(db_session, preview_body.model_copy(update={
        "request_id": uuid4(), "dry_run": False, "preview_job_id": UUID(preview.id)}), actor="test")
    existing = ingest.prepare_reindex_job(db_session, paper, record)
    db_session.commit()
    monkeypatch.setattr(ingest, "count_running_jobs", lambda *a: 0)
    maintenance_service.execute(db_session, apply.id)
    report = apply.payload["report"]
    assert report["skipped_active"] == 1 and report["failed"] == 0 and report["queued"] == 0
    assert existing.payload.get("maintenance_job_id") is None
