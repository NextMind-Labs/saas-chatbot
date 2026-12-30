import secrets
from dataclasses import dataclass
from datetime import timedelta

import jwt
from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rate_limit import enforce
from app.core.security import decode_access_token, hash_api_key
from app.db.session import as_utc, get_db, utcnow
from app.models import APIKey, Tenant, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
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
        token_version = int(payload["tv"])
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.tenant_id == tenant_id,
            User.is_active.is_(True),
        )
    )
    if not user or user.token_version != token_version:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    if not user.tenant.is_active:
        raise HTTPException(status_code=403, detail="Tenant is inactive")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    return user


@dataclass(frozen=True)
class ApiCaller:
    tenant: Tenant
    key_id: int
    scopes: tuple[str, ...]


def get_api_caller(
    request: Request,
    x_api_key: str = Header(..., alias="X-API-Key", max_length=200),
    db: Session = Depends(get_db),
) -> ApiCaller:
    prefix = x_api_key.split(".", 1)[0]
    api_key = db.scalar(select(APIKey).where(APIKey.prefix == prefix)) if "." in x_api_key else None

    valid = (
        api_key is not None
        and secrets.compare_digest(hash_api_key(x_api_key), api_key.key_hash)
        and api_key.revoked_at is None
        and (api_key.expires_at is None or as_utc(api_key.expires_at) > utcnow())
    )
    if not valid:
        raise HTTPException(status_code=401, detail="Invalid API key")

    tenant = db.get(Tenant, api_key.tenant_id)
    if not tenant or not tenant.is_active:
        raise HTTPException(status_code=403, detail="Tenant is inactive")

    enforce("api_key", str(api_key.id), 120, 60)

    now = utcnow()
    if api_key.last_used_at is None or now - as_utc(api_key.last_used_at) > timedelta(minutes=5):
        api_key.last_used_at = now
        db.commit()
    return ApiCaller(tenant=tenant, key_id=api_key.id, scopes=tuple(api_key.scopes or ()))


def require_scope(scope: str):
    def check(caller: ApiCaller = Depends(get_api_caller)) -> ApiCaller:
        if scope not in caller.scopes:
            raise HTTPException(status_code=403, detail=f"This API key lacks the '{scope}' scope")
        return caller

    return check
