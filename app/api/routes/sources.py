from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.core.rate_limit import enforce
from app.db.session import get_db, utcnow
from app.models import User, WebsiteSource
from app.schemas.integration import WebsiteFields, WebsiteResponse, WebsiteUpdate
from app.services import documents, jobs, website
from app.services.usage import audit

router = APIRouter(prefix="/sources/websites", tags=["Automatic sources"])


def _own(db: Session, admin: User, source_id: int) -> WebsiteSource:
    source = db.scalar(
        select(WebsiteSource).where(
            WebsiteSource.id == source_id, WebsiteSource.tenant_id == admin.tenant_id
        )
    )
    if not source:
        raise HTTPException(status_code=404, detail="Website not found")
    return source


def _queue(db: Session, source: WebsiteSource) -> None:
    source.status = "queued"
    source.next_sync_at = utcnow() + timedelta(hours=source.every_hours)
    jobs.enqueue_once(db, source.tenant_id, jobs.WEBSITE, source.id)


@router.get("", response_model=list[WebsiteResponse])
def list_websites(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db.scalars(
        select(WebsiteSource)
        .where(WebsiteSource.tenant_id == admin.tenant_id)
        .order_by(WebsiteSource.id)
    ).all()


@router.post("", response_model=WebsiteResponse, status_code=201)
def add_website(
    data: WebsiteFields, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    enforce("website_add", str(admin.tenant_id), 20, 3600)
    try:
        url = website.normalize_url(data.url)
    except website.WebsiteError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    existing = db.scalars(
        select(WebsiteSource.url).where(WebsiteSource.tenant_id == admin.tenant_id)
    ).all()
    if url in existing:
        raise HTTPException(status_code=409, detail="This website was already added")
    if len(existing) >= 3:
        raise HTTPException(status_code=400, detail="At most 3 websites are allowed")
    source = WebsiteSource(
        tenant_id=admin.tenant_id, url=url, **data.model_dump(exclude={"url"})
    )
    db.add(source)
    db.flush()
    _queue(db, source)
    audit(db, admin.tenant_id, "website.added", url, admin.id)
    db.commit()
    return source


@router.patch("/{source_id}", response_model=WebsiteResponse)
def update_website(
    source_id: int,
    data: WebsiteUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    source = _own(db, admin, source_id)
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(source, field, value)
    if source.is_active:
        _queue(db, source)
    audit(db, admin.tenant_id, "website.updated", source.url, admin.id)
    db.commit()
    return source


@router.post("/{source_id}/sync", response_model=WebsiteResponse, status_code=202)
def sync_now(
    source_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    enforce("website_sync", str(admin.tenant_id), 12, 3600)
    source = _own(db, admin, source_id)
    source.is_active = True
    _queue(db, source)
    db.commit()
    return source


@router.delete("/{source_id}")
def remove_website(
    source_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    """Removes the website and everything that was learned from it."""
    source = _own(db, admin, source_id)
    pages = website.source_documents(db, source)
    audit(db, admin.tenant_id, "website.removed", source.url, admin.id)
    db.delete(source)  # first, so a running sync cannot add pages again
    db.commit()
    for document in pages:
        documents.delete(db, document, admin.id)
    return {"message": "Website removed"}
