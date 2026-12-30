import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.core.security import hash_api_key
from app.db.session import get_db, utcnow
from app.models import APIKey, User
from app.schemas.api_key import APIKeyCreate, APIKeyCreatedResponse, APIKeyResponse
from app.services.usage import audit

router = APIRouter(prefix="/api-keys", tags=["API Keys"])


@router.post("", response_model=APIKeyCreatedResponse, status_code=201)
def create_api_key(
    data: APIKeyCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    """The full key is returned here once and can never be read again."""
    prefix = "sk_live_" + secrets.token_hex(6)
    raw_key = f"{prefix}.{secrets.token_urlsafe(32)}"
    api_key = APIKey(
        tenant_id=admin.tenant_id,
        created_by=admin.id,
        name=data.name,
        prefix=prefix,
        key_hash=hash_api_key(raw_key),
        scopes=sorted(set(data.scopes)),
        expires_at=utcnow() + timedelta(days=data.expires_in_days) if data.expires_in_days else None,
    )
    db.add(api_key)
    audit(db, admin.tenant_id, "api_key.created", f"{data.name} ({prefix})", admin.id)
    db.commit()
    return APIKeyCreatedResponse(
        **APIKeyResponse.model_validate(api_key).model_dump(), api_key=raw_key
    )


@router.get("", response_model=list[APIKeyResponse])
def list_api_keys(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db.scalars(
        select(APIKey).where(APIKey.tenant_id == admin.tenant_id).order_by(APIKey.id.desc())
    ).all()


@router.delete("/{key_id}")
def revoke_api_key(
    key_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    api_key = db.scalar(
        select(APIKey).where(APIKey.id == key_id, APIKey.tenant_id == admin.tenant_id)
    )
    if not api_key:
        raise HTTPException(status_code=404, detail="API key not found")
    if api_key.revoked_at is None:
        api_key.revoked_at = utcnow()
        audit(db, admin.tenant_id, "api_key.revoked", api_key.prefix, admin.id)
        db.commit()
    return {"message": "API key revoked successfully"}
