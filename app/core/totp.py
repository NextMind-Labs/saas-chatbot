"""Two-step login codes (RFC 6238), as shown by Google Authenticator and similar apps."""
import base64
import hashlib
import hmac
import struct
import time
from urllib.parse import quote

from app.core.config import settings


def secret_for(user_id: int, salt: str) -> bytes:
    """Derived from the server secret, so a stolen database alone reveals no codes."""
    return hmac.new(
        settings.JWT_SECRET_KEY.encode(), f"totp:{user_id}:{salt}".encode(), hashlib.sha256
    ).digest()[:20]


def as_text(secret: bytes) -> str:
    return base64.b32encode(secret).decode()


def uri(secret: bytes, email: str) -> str:
    issuer = quote(settings.APP_NAME)
    return f"otpauth://totp/{issuer}:{quote(email)}?secret={as_text(secret)}&issuer={issuer}"


def code_at(secret: bytes, step: int) -> str:
    digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def matching_step(secret: bytes, code: str, after_step: int) -> int | None:
    """The time step of a valid code, or None. A code can never be used twice."""
    now = int(time.time()) // 30
    code = code.replace(" ", "")
    for step in (now, now - 1, now + 1):  # phones may be a little off
        if step > after_step and hmac.compare_digest(code_at(secret, step).encode(), code.encode()):
            return step
    return None
