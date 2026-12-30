"""Tenant limits, monthly usage and the audit trail."""
from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.session import upsert, utcnow
from app.models import AuditLog, Document, Tenant, UsageCounter


def current_period() -> str:
    return utcnow().strftime("%Y-%m")


def reserve_message(db: Session, tenant: Tenant) -> str:
    """Count the message first, atomically, so parallel requests cannot pass the limit."""
    period = current_period()
    used = db.execute(
        upsert(UsageCounter)
        .values(tenant_id=tenant.id, period=period, messages=1, prompt_tokens=0, output_tokens=0)
        .on_conflict_do_update(
            index_elements=["tenant_id", "period"], set_={"messages": UsageCounter.messages + 1}
        )
        .returning(UsageCounter.messages)
    ).scalar_one()
    if used > tenant.monthly_messages:
        db.rollback()
        raise HTTPException(status_code=429, detail="The monthly message limit has been reached")
    db.commit()
    return period


def _add(db: Session, tenant_id: int, period: str, **amounts: int) -> None:
    db.execute(
        update(UsageCounter)
        .where(UsageCounter.tenant_id == tenant_id, UsageCounter.period == period)
        .values({getattr(UsageCounter, k): getattr(UsageCounter, k) + v for k, v in amounts.items()})
    )


def refund_message(db: Session, tenant_id: int, period: str) -> None:
    _add(db, tenant_id, period, messages=-1)
    db.commit()


def add_tokens(db: Session, tenant_id: int, period: str, prompt: int, output: int) -> None:
    _add(db, tenant_id, period, prompt_tokens=prompt, output_tokens=output)


def storage_totals(db: Session, tenant_id: int) -> tuple[int, int]:
    count, size = db.execute(
        select(func.count(Document.id), func.coalesce(func.sum(Document.size_bytes), 0)).where(
            Document.tenant_id == tenant_id
        )
    ).one()
    return count, int(size)


def check_storage(db: Session, tenant: Tenant, extra_bytes: int, new_document: bool) -> None:
    count, size = storage_totals(db, tenant.id)
    if new_document and count >= tenant.max_documents:
        raise HTTPException(status_code=403, detail="Your plan's document limit has been reached")
    if size + extra_bytes > tenant.max_storage_mb * 1024 * 1024:
        raise HTTPException(status_code=403, detail="Your plan's storage limit has been reached")


def audit(
    db: Session,
    tenant_id: int,
    action: str,
    target: str | None = None,
    user_id: int | None = None,
    ip: str | None = None,
) -> None:
    """Added to the current transaction, so the record and the change succeed together."""
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            action=action,
            target=(target or "")[:255] or None,
            ip=ip,
        )
    )
