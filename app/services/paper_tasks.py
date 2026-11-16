"""Serialize paper admission with deletion; active jobs survive stage commits."""

from sqlalchemy import select

from app.db.models import IngestionJob, Paper


class PaperTaskConflict(ValueError):
    """A paper is deleted or already owned by an active content task."""

    def __init__(self, message, *, active_job_id=None):
        super().__init__(message)
        self.active_job_id = active_job_id


def lock_live(session, paper_id):
    session.flush()
    paper = session.scalar(select(Paper).where(Paper.id == paper_id).with_for_update()
        .execution_options(populate_existing=True))
    if paper is None or paper.deleted_at is not None:
        raise PaperTaskConflict("paper was deleted or no longer exists")
    return paper


def require_idle(session, paper_id, *, exclude_job_id=None):
    paper = lock_live(session, paper_id)
    # Figure publication has its own revision/cancellation protocol. Content
    # admission owns this row lock until the job and its paper_id are committed.
    query = select(IngestionJob.id).where(IngestionJob.paper_id == paper_id,
        IngestionJob.stage.not_in(("COMPLETED", "FAILED")), IngestionJob.kind != "figures")
    if exclude_job_id:
        query = query.where(IngestionJob.id != exclude_job_id)
    active = session.scalar(query.limit(1))
    if active:
        raise PaperTaskConflict(f"paper has an active task: {active}", active_job_id=active)
    return paper