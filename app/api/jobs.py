"""Ingestion job status endpoint (MVP-SPEC section 2)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import require_read, require_write
from app.db.session import get_db
from app.schemas.job import JobListOut, JobOut, QueueOut
from app.services import ingestion_service
from app.services.api_key_service import AuthIdentity, ROLE_ADMIN
from app.workers import queue as job_queue

# Read door (plan D2): the three GETs are reads; POST /{job_id}/retry keeps its
# own write gate.
router = APIRouter(
    prefix="/api/jobs",
    tags=["jobs"],
    dependencies=[Depends(require_read)],
)


@router.get("/queue", response_model=QueueOut)
def get_queue() -> QueueOut:
    """Depth of the in-process ingestion queue (2026-09-19).

    ``concurrency`` is the ceiling (``INGEST_CONCURRENCY``), ``running`` the
    pipelines currently executing and ``queued`` the uploads waiting for a free
    slot. Declared before ``/{job_id}`` on purpose: the path parameter would
    otherwise swallow ``queue``.
    """
    return QueueOut.model_validate(job_queue.stats())


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str, session: Session = Depends(get_db), identity: AuthIdentity = Depends(require_read)) -> JobOut:
    """Return the current stage/progress of one ingestion job."""
    job = ingestion_service.get_job(session, job_id)
    if job is None or (job.kind == "cleanup" and identity.role != ROLE_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="job not found"
        )
    return JobOut.model_validate(ingestion_service.serialize_job(job))


@router.post(
    "/{job_id}/retry",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_write)],
    responses={409: {"description": "Job is not failed, paper was deleted, or another content task is active"}},
)
def retry_job(
    job_id: str,
    session: Session = Depends(get_db),
) -> JobOut:
    """Re-drive a FAILED job (plan section 22).

    Jobs that failed after the STORED checkpoint resume with PARSING -> INDEXING
    on top of the surviving paper row and stored original; jobs that failed
    before it redo the download/store transaction from the job payload. The
    response is the reset job (``QUEUED``); poll ``GET /api/jobs/{id}`` as with
    any ingestion.
    """
    existing = ingestion_service.get_job(session, job_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="job not found"
        )
    if existing.kind in ("maintenance", "cleanup"):
        raise HTTPException(status_code=409, detail="maintenance tasks require inspection and a new preview; automatic retry is not supported")
    if existing.kind == "figures":
        from app.services.figure_service import request_extraction, FigureError
        try:
            request_extraction(session, existing.paper_id, force=True, retry_job=existing)
        except FigureError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code, "message": str(exc)}) from exc
        return JobOut.model_validate(ingestion_service.serialize_job(existing))
    from app.services.paper_tasks import PaperTaskConflict

    try:
        prepared = ingestion_service.prepare_retry(session, job_id)
    except PaperTaskConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if prepared is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="only FAILED jobs can be retried",
        )
    queued = job_queue.submit(session, job_id, job_queue.KIND_RETRY) or prepared
    return JobOut.model_validate(ingestion_service.serialize_job(queued))


@router.get("", response_model=JobListOut)
def list_jobs(
    limit: int = Query(ingestion_service.DEFAULT_JOB_LIMIT, ge=1, le=200),
    offset: int = Query(0, ge=0, description="rows to skip (newest first)"),
    stage: str | None = Query(
        default=None, description="only jobs observed in this stage"
    ),
    paper_id: UUID | None = Query(default=None),
    session: Session = Depends(get_db),
    identity: AuthIdentity = Depends(require_read),
) -> JobListOut:
    """List recent jobs newest first, pageable and filterable (2026-09-23).

    ``limit`` + ``offset`` walk the history server-side (the WebUI's job tab pages
    with them) and ``total`` always counts the *filtered* set, so the browser can
    render "第 x / y 页" from one response. An unknown ``stage`` is a 422: a typo
    must not look like "no such jobs".
    """
    if stage is not None and stage not in ingestion_service.STAGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"unknown stage: {stage} "
                f"(expected one of {', '.join(ingestion_service.STAGES)})"
            ),
        )
    rows, total = ingestion_service.list_jobs(
        session, limit=limit, offset=offset, stage=stage,
        paper_id=str(paper_id) if paper_id else None,
        exclude_kinds=("cleanup",) if identity.role != ROLE_ADMIN else (),
    )
    return JobListOut(
        total=total,
        limit=limit,
        offset=offset,
        stage=stage,
        jobs=[JobOut.model_validate(ingestion_service.serialize_job(row)) for row in rows],
    )


__all__ = ["router"]
