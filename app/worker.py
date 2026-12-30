"""Background worker: indexes documents, delivers webhooks, cleans old rows.

    python -m app.worker"""
import logging
import signal
import threading
import time
from datetime import timedelta

from sqlalchemy import delete, select

from app.core.config import settings
from app.core.logging import setup_logging
from app.db.session import SessionLocal, utcnow
from app.models import AnswerCache, Conversation, Job, Lead, JobStatus, RateLimit, WebhookEndpoint, WebsiteSource
from app.services import jobs, webhooks, website
from app.services.ingestion import RetryableIngestionError, ingest_document, mark_failed

log = logging.getLogger(__name__)

_CLEANUP_EVERY = 3600


def _run_webhook(db, job: Job) -> None:
    endpoint = db.get(WebhookEndpoint, job.resource_id)
    if endpoint is None or not endpoint.is_active:
        return
    try:
        endpoint.last_status = f"OK {webhooks.deliver(endpoint, job.payload)}"
    except webhooks.WebhookError as exc:
        endpoint.last_status = str(exc)[:200]
        raise
    finally:
        db.commit()


def run_once() -> bool:
    """Process one job. Returns False when there is nothing to do."""
    with SessionLocal() as db:
        job = jobs.claim_next(db)
        if job is None:
            return False
        job_id, document_id = job.id, job.resource_id
        try:
            if job.attempts > settings.JOB_MAX_ATTEMPTS:
                # It killed its worker several times already (for example a hostile file).
                raise RuntimeError("Job was interrupted too many times")
            if job.type == jobs.INGEST:
                ingest_document(db, document_id, lambda: jobs.heartbeat(db, job_id))
            elif job.type == jobs.WEBHOOK:
                _run_webhook(db, job)
            elif job.type == jobs.WEBSITE:
                website.sync(db, document_id, lambda: jobs.heartbeat(db, job_id))
            jobs.finish(db, job_id)
        except (RetryableIngestionError, webhooks.WebhookError) as exc:
            db.rollback()
            db.refresh(job)
            will_retry = jobs.fail(db, job, str(exc), retry=True)
            log.warning("Job %s failed (retry=%s): %s", job_id, will_retry, exc)
            if job.type == jobs.INGEST:
                mark_failed(db, document_id, str(exc), will_retry)
        except Exception as exc:
            log.exception("Job %s crashed", job_id)
            db.rollback()
            db.refresh(job)
            jobs.fail(db, job, repr(exc), retry=False)
            if job.type == jobs.INGEST:
                mark_failed(db, document_id, "Unexpected error while processing the document")
            elif job.type == jobs.WEBSITE and (source := db.get(WebsiteSource, document_id)):
                source.status, source.last_error = "failed", "Unexpected error"
                db.commit()
    return True


def schedule_websites() -> None:
    """Queue every website whose next reading is due."""
    now = utcnow()
    with SessionLocal() as db:
        due = db.scalars(
            select(WebsiteSource)
            .where(WebsiteSource.is_active.is_(True), WebsiteSource.next_sync_at <= now)
            .with_for_update(skip_locked=True)
        ).all()
        for source in due:
            source.next_sync_at = now + timedelta(hours=source.every_hours)
            jobs.enqueue_once(db, source.tenant_id, jobs.WEBSITE, source.id)
        db.commit()


def cleanup() -> None:
    now = utcnow()
    with SessionLocal() as db:
        db.execute(delete(RateLimit).where(RateLimit.expires_at < now))
        db.execute(
            delete(Job).where(
                Job.status.in_((JobStatus.DONE, JobStatus.FAILED)),
                Job.finished_at < now - timedelta(days=14),
            )
        )
        db.execute(
            delete(AnswerCache).where(
                AnswerCache.created_at < now - timedelta(days=settings.ANSWER_CACHE_DAYS)
            )
        )
        if settings.CONVERSATION_RETENTION_DAYS > 0:
            limit = now - timedelta(days=settings.CONVERSATION_RETENTION_DAYS)
            db.execute(delete(Lead).where(Lead.is_done.is_(True), Lead.created_at < limit))
            db.execute(delete(Conversation).where(Conversation.updated_at < limit))
        db.commit()


def run_forever(stop: threading.Event) -> None:
    log.info("Worker started")
    last_cleanup = last_schedule = 0.0
    while not stop.is_set():
        try:
            if time.monotonic() - last_cleanup > _CLEANUP_EVERY or not last_cleanup:
                cleanup()
                last_cleanup = time.monotonic()
            if time.monotonic() - last_schedule > 60 or not last_schedule:
                schedule_websites()
                last_schedule = time.monotonic()
            if not run_once():
                stop.wait(settings.WORKER_POLL_SECONDS)
        except Exception:  # e.g. the database restarted: keep the worker alive
            log.exception("Worker loop error")
            stop.wait(10)
    log.info("Worker stopped")


def main() -> None:
    setup_logging()
    stop = threading.Event()
    for name in ("SIGINT", "SIGTERM"):
        signal.signal(getattr(signal, name), lambda *_: stop.set())
    run_forever(stop)


if __name__ == "__main__":
    main()
