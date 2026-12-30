"""Durable job queue on top of the main database.

PostgreSQL's FOR UPDATE SKIP LOCKED makes this safe with several workers, and it means
one less server (Redis) to install, secure and back up on a small machine."""
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import utcnow
from app.models import Document, DocumentStatus, Job, JobStatus

INGEST = "ingest_document"
WEBHOOK = "deliver_webhook"
WEBSITE = "sync_website"


def enqueue_once(db: Session, tenant_id: int, job_type: str, resource_id: int) -> None:
    """Queue a job unless the same one is already waiting. The caller commits."""
    waiting = db.scalar(
        select(Job.id).where(
            Job.type == job_type,
            Job.resource_id == resource_id,
            Job.status == JobStatus.QUEUED,
        )
    )
    if not waiting:
        db.add(Job(tenant_id=tenant_id, type=job_type, resource_id=resource_id))


def enqueue_ingestion(db: Session, document: Document) -> None:
    """Queue a document. The caller commits. A document is never queued twice."""
    document.status = DocumentStatus.QUEUED
    document.error_message = None
    enqueue_once(db, document.tenant_id, INGEST, document.id)


def claim_next(db: Session) -> Job | None:
    now = utcnow()
    stale = now - timedelta(minutes=settings.JOB_STALE_MINUTES)
    job = db.scalar(
        select(Job)
        .where(
            or_(
                (Job.status == JobStatus.QUEUED) & (Job.run_after <= now),
                # its worker died (power cut, restart): pick the job up again
                (Job.status == JobStatus.RUNNING) & (Job.heartbeat_at < stale),
            )
        )
        .order_by(Job.run_after, Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        db.rollback()
        return None
    job.status = JobStatus.RUNNING
    job.attempts += 1
    job.heartbeat_at = now
    db.commit()
    return job


def heartbeat(db: Session, job_id: int) -> None:
    db.execute(update(Job).where(Job.id == job_id).values(heartbeat_at=utcnow()))
    db.commit()


def finish(db: Session, job_id: int) -> None:
    db.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(status=JobStatus.DONE, finished_at=utcnow(), last_error=None)
    )
    db.commit()


def fail(db: Session, job: Job, error: str, retry: bool) -> bool:
    """Returns True when the job will be retried."""
    again = retry and job.attempts < settings.JOB_MAX_ATTEMPTS
    values = {"last_error": error[:500]}
    if again:
        delay = 30 * 4 ** (job.attempts - 1)  # 30s, 2min, 8min
        values |= {"status": JobStatus.QUEUED, "run_after": utcnow() + timedelta(seconds=delay)}
    else:
        values |= {"status": JobStatus.FAILED, "finished_at": utcnow()}
    db.execute(update(Job).where(Job.id == job.id).values(**values))
    db.commit()
    return again
