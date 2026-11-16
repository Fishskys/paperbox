"""Paper admission and deletion share a durable active-task boundary."""

import pytest
from sqlalchemy import select

from app.db.models import IngestionJob, Paper, PaperFile, new_uuid
from app.services import ingestion_service as ingest, paper_service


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
