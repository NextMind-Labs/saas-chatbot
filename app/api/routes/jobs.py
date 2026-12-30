from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.core.config import settings
from app.db.session import get_db
from app.models import Document, IngestionJob, JobStatus, User
from app.schemas.job import JobOverview, JobResponse
from app.services import jobs, signals

router = APIRouter(prefix="/jobs", tags=["Jobs"])


def _get_tenant_job(db: Session, tenant_id: int, job_id: int) -> IngestionJob:
    job = db.scalar(
        select(IngestionJob).where(
            IngestionJob.id == job_id,
            IngestionJob.tenant_id == tenant_id,
        )
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("", response_model=list[JobResponse])
def list_jobs(
    status: str | None = Query(None),
    document_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = select(IngestionJob).where(IngestionJob.tenant_id == current_user.tenant_id)
    if status:
        if status not in JobStatus.ALL:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status. Allowed: {', '.join(JobStatus.ALL)}",
            )
        query = query.where(IngestionJob.status == status)
    if document_id is not None:
        query = query.where(IngestionJob.document_id == document_id)
    return db.scalars(query.order_by(IngestionJob.id.desc()).limit(limit)).all()


@router.get("/overview", response_model=JobOverview)
def jobs_overview(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Queue health. A growing 'oldest_queued_age_seconds' means no worker is running."""
    rows = db.execute(
        select(IngestionJob.status, func.count())
        .where(IngestionJob.tenant_id == current_user.tenant_id)
        .group_by(IngestionJob.status)
    ).all()
    counts = {status: 0 for status in JobStatus.ALL}
    counts.update({status: n for status, n in rows})

    oldest = db.scalar(
        select(func.min(IngestionJob.created_at)).where(
            IngestionJob.tenant_id == current_user.tenant_id,
            IngestionJob.status == JobStatus.QUEUED,
        )
    )
    age = None
    if oldest is not None:
        if oldest.tzinfo is None:
            oldest = oldest.replace(tzinfo=timezone.utc)
        age = max(0, int((datetime.now(timezone.utc) - oldest).total_seconds()))

    return JobOverview(
        counts=counts,
        oldest_queued_age_seconds=age,
        embedded_worker=settings.EMBEDDED_WORKER,
        redis=signals.redis_status(),
    )


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return _get_tenant_job(db, current_user.tenant_id, job_id)


@router.post("/{job_id}/retry", response_model=JobResponse, status_code=202)
def retry_job(
    job_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Queue a fresh attempt for a failed job's document."""
    job = _get_tenant_job(db, current_user.tenant_id, job_id)
    if job.status != JobStatus.FAILED:
        raise HTTPException(status_code=409, detail="Only failed jobs can be retried")

    document = db.scalar(
        select(Document).where(
            Document.id == job.document_id,
            Document.tenant_id == current_user.tenant_id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="The document no longer exists")

    return jobs.enqueue_ingestion(db, document)
