"""Signed outgoing webhooks. Delivery is at-least-once: receivers de-duplicate by event id."""
import hashlib
import hmac
import ipaddress
import json
import socket
import time
import uuid
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import webhook_secret
from app.db.session import utcnow
from app.models import Job, WebhookEndpoint
from app.services.jobs import WEBHOOK

EVENTS = ("document.indexed", "document.failed", "question.unanswered")


class WebhookError(Exception):
    pass


def _public_address(host: str, port: int) -> str:
    """Resolve once and return an address that is safe to call (SSRF protection)."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise WebhookError("The webhook host name could not be resolved") from exc
    addresses = [info[4][0] for info in found]
    if not settings.WEBHOOK_ALLOW_PRIVATE_NETWORKS:
        for address in addresses:
            ip = ipaddress.ip_address(address.split("%")[0])
            ip = getattr(ip, "ipv4_mapped", None) or ip
            if not ip.is_global or ip.is_multicast:
                raise WebhookError("The webhook address points to a private network")
    return addresses[0]


def validate_url(url: str) -> None:
    parts = urlsplit(url)
    allowed = {"https", "http"} if settings.WEBHOOK_ALLOW_PRIVATE_NETWORKS else {"https"}
    if parts.scheme not in allowed or not parts.hostname:
        raise WebhookError("The webhook URL must start with https://")
    if parts.username or parts.password:
        raise WebhookError("The webhook URL must not contain credentials")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as exc:
        raise WebhookError("The webhook URL has an invalid port") from exc
    _public_address(parts.hostname, port)


def emit(db: Session, tenant_id: int, event: str, data: dict) -> None:
    """Queue `event` for every subscribed endpoint. The caller commits."""
    endpoints = db.scalars(
        select(WebhookEndpoint).where(
            WebhookEndpoint.tenant_id == tenant_id, WebhookEndpoint.is_active.is_(True)
        )
    ).all()
    for endpoint in endpoints:
        if event in endpoint.events:
            queue_delivery(db, endpoint, event, data)


def queue_delivery(db: Session, endpoint: WebhookEndpoint, event: str, data: dict) -> None:
    payload = {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": event,
        "created_at": utcnow().isoformat(),
        "data": data,
    }
    db.add(
        Job(
            tenant_id=endpoint.tenant_id,
            type=WEBHOOK,
            resource_id=endpoint.id,
            payload=payload,
        )
    )


def sign(secret: str, timestamp: str, body: bytes) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def deliver(endpoint: WebhookEndpoint, payload: dict) -> int:
    parts = urlsplit(endpoint.url)
    validate_url(endpoint.url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    # Connect to the exact address that was checked, so DNS cannot change in between.
    address = _public_address(parts.hostname, port)
    literal = f"[{address}]" if ":" in address else address
    target = f"{parts.scheme}://{literal}:{port}{parts.path or '/'}"
    if parts.query:
        target += f"?{parts.query}"

    body = json.dumps(payload, ensure_ascii=False).encode()
    timestamp = str(int(time.time()))
    signature = sign(webhook_secret(endpoint.id, endpoint.secret_salt), timestamp, body)
    try:
        with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
            with client.stream(
                "POST",
                target,
                content=body,
                headers={
                    "Host": parts.netloc,
                    "Content-Type": "application/json",
                    "User-Agent": "SaaS-Chatbot-Webhook/1",
                    "X-Webhook-Id": payload["id"],
                    "X-Webhook-Timestamp": timestamp,
                    "X-Webhook-Signature": f"sha256={signature}",
                },
                extensions={"sni_hostname": parts.hostname},
            ) as response:
                status = response.status_code  # the body is never read
    except httpx.HTTPError as exc:
        raise WebhookError(f"Delivery failed: {type(exc).__name__}") from exc
    if not 200 <= status < 300:
        raise WebhookError(f"The endpoint answered HTTP {status}")
    return status
