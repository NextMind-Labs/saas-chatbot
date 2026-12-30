import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

password_hash = PasswordHash.recommended()

# Verified when the account does not exist, so response time does not reveal which emails do.
_DUMMY_HASH = password_hash.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    if hashed_password is None:
        password_hash.verify(plain_password, _DUMMY_HASH)
        return False
    return password_hash.verify(plain_password, hashed_password)


def _encode(payload: dict, lifetime: timedelta) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {**payload, "iat": now, "exp": now + lifetime},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def _decode(token: str, expected_type: str) -> dict:
    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["exp", "iat"]},
    )
    if payload.get("typ") != expected_type:  # a widget token must never work as a login
        raise jwt.InvalidTokenError("Wrong token type")
    return payload


def create_access_token(user_id: int, tenant_id: int, token_version: int) -> str:
    return _encode(
        {"typ": "access", "sub": str(user_id), "tenant_id": tenant_id, "tv": token_version},
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def decode_access_token(token: str) -> dict:
    return _decode(token, "access")


def create_widget_token(widget_id: int, session_id: str) -> str:
    return _encode(
        {"typ": "widget", "sub": session_id, "wid": widget_id}, timedelta(hours=12)
    )


def decode_widget_token(token: str) -> dict:
    return _decode(token, "widget")


def hash_api_key(api_key: str) -> str:
    # The key carries 256 random bits, so a fast hash is safe here (unlike passwords).
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def webhook_secret(webhook_id: int, salt: str) -> str:
    """Derived from the server secret, so it is never stored in the database."""
    digest = hmac.new(
        settings.JWT_SECRET_KEY.encode(), f"webhook:{webhook_id}:{salt}".encode(), hashlib.sha256
    ).hexdigest()
    return f"whsec_{digest}"
