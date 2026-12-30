"""Allowed-origin helpers for API keys used in browsers. Pure Python."""
import fnmatch
import re

_ORIGIN_RE = re.compile(r"^https?://[a-z0-9.*-]+(:\d{1,5})?$")


def normalize_origin(value: str) -> str:
    v = (value or "").strip().lower().rstrip("/")
    if not _ORIGIN_RE.match(v):
        raise ValueError(
            f"Invalid origin '{value}'. Use the form https://www.example.com "
            "or https://*.example.com (no path)"
        )
    return v


def origin_allowed(origin: str | None, allowed: list[str] | None) -> bool:
    """No allow-list => any origin. No Origin header => not a browser (server-to-server),
    which an origin list cannot police, so it is allowed."""
    if not allowed:
        return True
    if not origin:
        return True
    origin = origin.strip().lower().rstrip("/")
    return any(fnmatch.fnmatchcase(origin, pattern) for pattern in allowed)
