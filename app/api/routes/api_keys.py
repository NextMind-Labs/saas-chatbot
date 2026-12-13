
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import APIKey, User
from app.api.dependencies import require_admin
from app.schemas.api_key import (
    APIKeyCreate,
    APIKeyCreatedResponse,
    APIKeyResponse,
)
from app.core.security import hash_api_key


router = APIRouter(
    prefix="/api-keys",
    tags=["API Keys"],
)


@router.post(
    "",
    response_model=APIKeyCreatedResponse,
    status_code=201,
)
def create_api_key(
    data: APIKeyCreate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    prefix = "sk_live_" + secrets.token_hex(6)
    secret = secrets.token_urlsafe(32)

    raw_api_key = f"{prefix}.{secret}"

    api_key = APIKey(
        tenant_id=current_user.tenant_id,
        created_by=current_user.id,
        name=data.name,
        prefix=prefix,
        key_hash=hash_api_key(raw_api_key),
    )

    db.add(api_key)
    db.commit()
    db.refresh(api_key)

    return APIKeyCreatedResponse(
        id=api_key.id,
        name=api_key.name,
        prefix=api_key.prefix,
        api_key=raw_api_key,
        created_at=api_key.created_at,
    )


@router.get("", response_model=list[APIKeyResponse])
def list_api_keys(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(APIKey).where(
            APIKey.tenant_id == current_user.tenant_id
        ).order_by(APIKey.created_at.desc())
    ).all()


@router.delete("/{key_id}", status_code=200)
def revoke_api_key(
    key_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    api_key = db.scalar(
        select(APIKey).where(
            APIKey.id == key_id,
            APIKey.tenant_id == current_user.tenant_id,
        )
    )

    if not api_key:
        raise HTTPException(
            status_code=404,
            detail="API key not found",
        )

    if api_key.revoked_at is None:
        api_key.revoked_at = datetime.now(timezone.utc)
        db.commit()

    return {
        "message": "API key revoked successfully"
    }
