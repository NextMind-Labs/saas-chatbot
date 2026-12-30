"""Fixed-window rate limiting stored in the main database, so limits hold across
processes and restarts without running Redis."""
import hashlib
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from app.db.session import SessionLocal, upsert
from app.models.system import RateLimit


def client_ip(request: Request) -> str:
    # Uvicorn rewrites this from X-Forwarded-For only for the trusted local proxy.
    return request.client.host if request.client else "unknown"


def enforce(scope: str, identity: str, limit: int, window_seconds: int) -> None:
    """Count one hit and raise 429 once `limit` is exceeded within the window."""
    now = int(time.time())
    window = now // window_seconds
    # Hashed: the table never holds readable IPs or emails.
    key = hashlib.sha256(f"{scope}|{identity}|{window}".encode()).hexdigest()
    expires = datetime.now(timezone.utc) + timedelta(seconds=window_seconds * 2)
    statement = (
        upsert(RateLimit)
        .values(key=key, count=1, expires_at=expires)
        .on_conflict_do_update(index_elements=["key"], set_={"count": RateLimit.count + 1})
        .returning(RateLimit.count)
    )
    with SessionLocal() as db:
        count = db.execute(statement).scalar_one()
        db.commit()
    if count > limit:
        retry = window_seconds - now % window_seconds
        raise HTTPException(
            status_code=429,
            detail="Too many requests, please try again later",
            headers={"Retry-After": str(retry)},
        )
