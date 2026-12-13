
import secrets

from fastapi import Depends, HTTPException, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session
import jwt

from app.db.session import get_db
from app.models import User, Tenant, APIKey
from app.core.security import (
    decode_access_token,
    hash_api_key,
)


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db),
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)

        user_id = int(payload["sub"])
        tenant_id = int(payload["tenant_id"])

    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
        )

    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.tenant_id == tenant_id,
            User.is_active.is_(True),
        )
    )

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive",
        )

    tenant = db.get(Tenant, tenant_id)

    if not tenant or not tenant.is_active:
        raise HTTPException(
            status_code=403,
            detail="Tenant is inactive",
        )

    return user


def require_admin(user: User = Depends(get_current_user)):
    if user.role not in ("owner", "admin"):
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions",
        )

    return user


def get_api_key_tenant(
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db),
):
    if "." not in x_api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
        )

    prefix = x_api_key.split(".", 1)[0]

    api_key = db.scalar(
        select(APIKey).where(
            APIKey.prefix == prefix,
            APIKey.revoked_at.is_(None),
        )
    )

    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
        )

    submitted_hash = hash_api_key(x_api_key)

    if not secrets.compare_digest(
        submitted_hash,
        api_key.key_hash,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
        )

    tenant = db.get(Tenant, api_key.tenant_id)

    if not tenant or not tenant.is_active:
        raise HTTPException(
            status_code=403,
            detail="Tenant is inactive",
        )

    return tenant
