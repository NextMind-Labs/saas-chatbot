"""Serves the exported Next.js site (app/web) with a strict Content-Security-Policy.

Next.js puts small inline scripts in each page. Instead of allowing every inline script,
each page's policy lists the exact hashes of its own."""
import base64
import hashlib
import re
from functools import lru_cache
from pathlib import Path

from starlette.staticfiles import StaticFiles

from app.core.middleware import CSP

_INLINE_SCRIPT = re.compile(rb"<script(?![^>]*\ssrc=)[^>]*>(.*?)</script>", re.S)


@lru_cache(maxsize=256)
def _policy(path: str, _mtime: int) -> str:
    hashes = {
        base64.b64encode(hashlib.sha256(body).digest()).decode()
        for body in _INLINE_SCRIPT.findall(Path(path).read_bytes())
        if body
    }
    allowed = " ".join(["'self'", *(f"'sha256-{h}'" for h in sorted(hashes))])
    return CSP.replace("script-src 'self'", f"script-src {allowed}")


class Site(StaticFiles):
    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        name = str(full_path)
        if name.endswith(".html"):
            response.headers["Content-Security-Policy"] = _policy(name, stat_result.st_mtime_ns)
            response.headers["Cache-Control"] = "no-cache"
        elif "/_next/static/" in scope["path"]:  # the file name changes with its content
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response
