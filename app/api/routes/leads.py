from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.db.session import get_db
from app.models import Lead, User
from app.schemas.growth import LeadResponse, LeadUpdate
from app.services.usage import audit

router = APIRouter(prefix="/leads", tags=["Contact requests"])


def _own(db: Session, admin: User, lead_id: int) -> Lead:
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.tenant_id == admin.tenant_id))
    if not lead:
        raise HTTPException(status_code=404, detail="Request not found")
    return lead


@router.get("", response_model=list[LeadResponse])
def list_leads(
    limit: int = Query(200, ge=1, le=500),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Lead)
        .where(Lead.tenant_id == admin.tenant_id)
        .order_by(Lead.is_done, Lead.id.desc())
        .limit(limit)
    ).all()


@router.patch("/{lead_id}", response_model=LeadResponse)
def update_lead(
    lead_id: int,
    data: LeadUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    lead = _own(db, admin, lead_id)
    lead.is_done = data.is_done
    db.commit()
    return lead


@router.delete("/{lead_id}")
def delete_lead(
    lead_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    lead = _own(db, admin, lead_id)
    audit(db, admin.tenant_id, "lead.deleted", str(lead.id), admin.id)
    db.delete(lead)
    db.commit()
    return {"message": "Request deleted"}
