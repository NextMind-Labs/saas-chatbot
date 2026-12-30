"""Pure ASGI middleware (BaseHTTPMiddleware would buffer the streamed answers)."""
import json
import logging
import re
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders

from app.core.config import settings

log = logging.getLogger("app.access")

WIDGET_API = "/api/v1/widget/"
_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'"
)


class GatewayMiddleware:
    """Request ids, access log, body-size limit, security headers and widget CORS."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        headers = Headers(scope=scope)
        path = scope["path"]
        incoming = headers.get("x-request-id", "")
        request_id = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        is_widget = path.startswith(WIDGET_API)
        started = time.perf_counter()
        status = 500

        async def send_wrapped(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                h = MutableHeaders(scope=message)
                h["X-Request-ID"] = request_id
                h["X-Content-Type-Options"] = "nosniff"
                h["Referrer-Policy"] = "strict-origin-when-cross-origin"
                if not path.startswith(("/docs", "/redoc")):
                    h.setdefault("Content-Security-Policy", CSP)
                    h["X-Frame-Options"] = "DENY"
                if settings.is_production:
                    h["Strict-Transport-Security"] = "max-age=31536000"
                if path.startswith("/api/"):
                    h.setdefault("Cache-Control", "no-store")
                if is_widget and headers.get("origin"):
                    # Any site may *reach* these endpoints; the route then checks the
                    # origin against the widget's allowlist. No cookies are involved.
                    h["Access-Control-Allow-Origin"] = headers["origin"]
                    h["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
                    h["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
                    h["Access-Control-Max-Age"] = "600"
                    h.add_vary_header("Origin")
            await send(message)

        try:
            if is_widget and scope["method"] == "OPTIONS":
                return await self._reply(send_wrapped, 204, None)

            limit = self._body_limit(path)
            length = headers.get("content-length")
            if length and length.isdigit() and int(length) > limit:
                return await self._reply(send_wrapped, 413, "Request body is too large")

            received = 0

            async def receive_limited():
                nonlocal received
                message = await receive()
                if message["type"] == "http.request":
                    received += len(message.get("body", b""))
                    if received > limit:  # chunked upload without a Content-Length
                        raise _BodyTooLarge
                return message

            try:
                await self.app(scope, receive_limited, send_wrapped)
            except _BodyTooLarge:
                await self._reply(send_wrapped, 413, "Request body is too large")
        finally:
            log.info(
                "%s %s %s %.0fms rid=%s",
                scope["method"], path, status, (time.perf_counter() - started) * 1000, request_id,
            )

    @staticmethod
    def _body_limit(path: str) -> int:
        if path.endswith("/documents"):
            return (settings.MAX_UPLOAD_MB + 1) * 1024 * 1024
        if path.endswith("/documents/text"):
            return 5 * 1024 * 1024
        return 256 * 1024

    @staticmethod
    async def _reply(send, status: int, detail: str | None):
        body = json.dumps({"detail": detail}).encode() if detail else b""
        headers = [(b"content-length", str(len(body)).encode())]
        if body:
            headers.append((b"content-type", b"application/json"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})


class _BodyTooLarge(Exception):
    pass
