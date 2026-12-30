"""Outgoing requests to addresses that customers type in (SSRF protection)."""
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx

from app.core.config import settings


class UnsafeAddress(Exception):
    pass


def public_address(host: str, port: int) -> str:
    """Resolve once and return an address that is safe to call."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise UnsafeAddress("The host name could not be resolved") from exc
    addresses = [info[4][0] for info in found]
    if not settings.WEBHOOK_ALLOW_PRIVATE_NETWORKS:
        for address in addresses:
            ip = ipaddress.ip_address(address.split("%")[0])
            ip = getattr(ip, "ipv4_mapped", None) or ip
            if not ip.is_global or ip.is_multicast:
                raise UnsafeAddress("The address points to a private network")
    return addresses[0]


def get(client: httpx.Client, url: str, max_bytes: int) -> tuple[int, httpx.Headers, bytes]:
    """GET without following redirects. The connection goes to the exact address that was
    checked, so DNS cannot answer differently in between."""
    parts = urlsplit(url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    address = public_address(parts.hostname, port)
    literal = f"[{address}]" if ":" in address else address
    target = f"{parts.scheme}://{literal}:{port}{parts.path or '/'}"
    if parts.query:
        target += f"?{parts.query}"
    body = b""
    with client.stream(
        "GET", target, headers={"Host": parts.netloc}, extensions={"sni_hostname": parts.hostname}
    ) as response:
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) > max_bytes:
                raise UnsafeAddress("The page is too large")
        return response.status_code, response.headers, body
