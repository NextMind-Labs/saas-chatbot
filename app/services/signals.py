"""Optional Redis wake-up signal. The database is the source of truth for jobs;
Redis only lets a sleeping worker react instantly instead of waiting for the next poll.
Any Redis problem silently falls back to plain polling."""
import logging
import math
import threading

from app.core.config import settings

log = logging.getLogger(__name__)

_KEY = "chatbot:jobs:wakeup"
_client = None
_client_failed = False


def _redis():
    global _client, _client_failed
    if not settings.REDIS_URL or _client_failed:
        return None
    if _client is None:
        try:
            import redis  # pure-Python client, imported lazily

            _client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
            _client.ping()
        except Exception as exc:
            log.warning("Redis unavailable (%s): falling back to DB polling", exc)
            _client_failed = True
            _client = None
    return _client


def notify() -> None:
    client = _redis()
    if client is None:
        return
    try:
        client.lpush(_KEY, "1")
        client.ltrim(_KEY, 0, 99)
    except Exception as exc:
        log.debug("Redis notify failed: %s", exc)


def wait(timeout: float, stop_event: threading.Event) -> None:
    """Sleep up to `timeout` seconds, returning early on a notification or on stop."""
    client = _redis()
    if client is not None:
        try:
            client.blpop(_KEY, timeout=max(1, math.ceil(timeout)))
            return
        except Exception as exc:
            log.debug("Redis wait failed: %s", exc)
    stop_event.wait(timeout)


def redis_status() -> dict:
    if not settings.REDIS_URL:
        return {"configured": False, "connected": False}
    return {"configured": True, "connected": _redis() is not None}
