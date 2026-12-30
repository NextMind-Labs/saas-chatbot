"""Keeps a company's public website in its knowledge base, without anyone uploading files."""
import hashlib
import html
import logging
import re
import time
from collections import Counter, deque
from collections.abc import Callable
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import utcnow
from app.models import Document, Tenant, WebsiteSource
from app.services import documents, net

log = logging.getLogger(__name__)

AGENT = "SaedniBot"
_MAX_PAGE = 3 * 1024 * 1024
_NOT_PAGES = re.compile(
    r"\.(jpe?g|png|gif|webp|svg|ico|css|js|json|xml|txt|pdf|zip|mp4|mp3|woff2?|docx?|xlsx?)$", re.I
)


class WebsiteError(Exception):
    """Shown to the customer as is."""


# ------------------------------------------------------------------ HTML -> text


class _Text(HTMLParser):
    ALWAYS_SKIP = {"script", "style", "noscript", "svg", "template", "iframe", "select"}
    CHROME = {"nav", "footer", "form", "button", "dialog"}
    # Text split by any other tag is separate words ("16 lectures" + "750 EGP").
    INLINE = {"a", "b", "strong", "em", "i", "u", "mark", "sup", "sub", "wbr", "abbr", "code"}
    BLOCK = {
        "p", "div", "section", "article", "main", "header", "ul", "ol", "li", "table", "tr", "br",
        "hr", "h1", "h2", "h3", "h4", "h5", "h6", "dl", "dt", "dd", "figure", "blockquote", "pre",
        "details", "summary", "aside",
    }

    def __init__(self, keep_chrome: bool):
        super().__init__(convert_charrefs=True)
        self.skip = self.ALWAYS_SKIP | (set() if keep_chrome else self.CHROME)
        self.skipping: list[str] = []
        self.parts: list[str] = []
        self.main: list[str] = []
        self.main_depth = 0
        self.title = ""
        self.links: list[str] = []
        self._in_title = False

    def _add(self, text):
        self.parts.append(text)
        if self.main_depth:
            self.main.append(text)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs).get("href") or "")
        if tag == "title" and not self.title:
            self._in_title = True
        if tag in self.skip:
            self.skipping.append(tag)
        if self.skipping:
            return
        if tag == "main":
            self.main_depth += 1
        if tag in self.BLOCK:
            self._add("\n")
            if tag in ("h1", "h2", "h3"):
                self._add("\n## ")
            elif tag == "li":
                self._add("- ")
        elif tag in ("td", "th"):
            self._add(" | ")
        elif tag not in self.INLINE:
            self._add(" ")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.skipping:
            while self.skipping.pop() != tag:
                pass
            return
        if self.skipping:
            return
        if tag == "main":
            self.main_depth = max(0, self.main_depth - 1)
        if tag in self.BLOCK:
            self._add("\n")
        elif tag not in self.INLINE:
            self._add(" ")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skipping:
            self._add(re.sub(r"\s+", " ", data))


def _lines(parts: list[str]) -> list[str]:
    lines = (re.sub(r"\s+", " ", line).strip() for line in "".join(parts).split("\n"))
    return [line for line in lines if line.strip("#-| ")]


def read_html(markup: str, keep_chrome: bool = False) -> tuple[str, list[str], list[str]]:
    """(title, lines of text, links). Menus and footers are dropped unless asked for."""
    parser = _Text(keep_chrome)
    parser.feed(markup)
    parser.close()
    lines = _lines(parser.parts if keep_chrome else parser.main or parser.parts)
    return " ".join(parser.title.split()), lines, parser.links


# ------------------------------------------------------------------ crawling


def _site(host: str | None) -> str:
    return (host or "").lower().removeprefix("www.")


def normalize_url(url: str) -> str:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    try:
        port = parts.port
    except ValueError as exc:
        raise WebsiteError("The website address is not valid") from exc
    if (
        parts.scheme not in ("http", "https") or not parts.hostname
        or "." not in parts.hostname and parts.hostname != "localhost" or "@" in parts.netloc
    ):
        raise WebsiteError("The website address is not valid")
    return f"{parts.scheme}://{parts.hostname.lower()}{f':{port}' if port else ''}"


class Crawler:
    def __init__(self, base: str, exclude: list[str], max_pages: int, pause: float = 0.3):
        self.base = base
        self.exclude = exclude
        self.max_pages = max_pages
        self.pause = pause
        self.client = httpx.Client(
            timeout=20, follow_redirects=False, trust_env=False,
            headers={"User-Agent": f"{AGENT}/1.0", "Accept": "text/html,application/xml"},
        )
        self.robots = RobotFileParser()

    def fetch(self, url: str) -> tuple[int, str, str]:
        """(status, final url, text). Follows redirects inside the same website only."""
        for _ in range(5):
            status, headers, body = net.get(self.client, url, _MAX_PAGE)
            if status in (301, 302, 303, 307, 308) and headers.get("location"):
                url = urljoin(url, headers["location"])
                parts = urlsplit(url)
                if parts.scheme not in ("http", "https") or _site(parts.hostname) != _site(
                    urlsplit(self.base).hostname
                ):
                    return 404, url, ""  # left the website
                continue
            kind = headers.get("content-type", "")
            if status == 200 and not re.search(r"html|xml|text/plain", kind):
                return 415, url, ""
            found = re.search(r"charset=[\"']?([\w-]+)", kind) or re.search(
                rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:2048]
            )
            charset = found[1] if found else "utf-8"
            charset = charset.decode() if isinstance(charset, bytes) else charset
            try:
                return status, url, body.decode(charset, "replace")
            except LookupError:
                return status, url, body.decode("utf-8", "replace")
        return 508, url, ""

    def path(self, url: str) -> str | None:
        """The page's path, or None when it must not be read."""
        parts = urlsplit(urljoin(self.base + "/", url.strip()))
        if parts.scheme not in ("http", "https") or _site(parts.hostname) != _site(
            urlsplit(self.base).hostname
        ):
            return None
        path = parts.path.rstrip("/") or "/"
        if _NOT_PAGES.search(path) or not self.robots.can_fetch(AGENT, self.base + path):
            return None
        plain = unquote(path)
        if any(plain == e or plain.startswith(e.rstrip("/") + "/") for e in self.exclude):
            return None
        return path

    def _sitemap(self) -> list[str]:
        waiting = deque(self.robots.site_maps() or [self.base + "/sitemap.xml"])
        paths: dict[str, None] = {}
        for _ in range(20):
            if not waiting:
                break
            url = waiting.popleft()
            if _site(urlsplit(url).hostname) != _site(urlsplit(self.base).hostname):
                continue
            try:
                status, _, text = self.fetch(url)
            except (httpx.HTTPError, net.UnsafeAddress):
                continue
            if status != 200:
                continue
            found = [html.unescape(u) for u in re.findall(r"<loc>\s*(.*?)\s*</loc>", text, re.S)]
            if "<sitemapindex" in text:
                waiting.extend(found)
            else:
                paths.update(dict.fromkeys(filter(None, map(self.path, found))))
        return list(paths)

    def run(self, progress: Callable[[], None] = lambda: None):
        """Returns ({path: (title, lines)}, paths that failed for now)."""
        try:
            status, final, text = self.fetch(self.base + "/robots.txt")
            self.base = "{0.scheme}://{0.netloc}".format(urlsplit(final))  # e.g. moved to www
        except net.UnsafeAddress as exc:
            raise WebsiteError(str(exc)) from exc
        except httpx.HTTPError as exc:
            raise WebsiteError("The website did not answer") from exc
        self.robots.parse(text.splitlines() if status == 200 else [])

        listed = self._sitemap()
        waiting = deque(dict.fromkeys(["/", *listed]))
        seen = set(waiting)
        pages: dict[str, tuple[str, list[str]]] = {}
        failed: set[str] = set()
        while waiting and len(pages) < self.max_pages:
            path = waiting.popleft()
            if self.path(path) is None:
                continue
            progress()
            try:
                status, _, markup = self.fetch(self.base + path)
            except (httpx.HTTPError, net.UnsafeAddress) as exc:
                log.info("Could not read %s%s: %s", self.base, path, exc)
                failed.add(path)
                continue
            if status == 429 or status >= 500:
                failed.add(path)
            elif status == 200:
                # The home page keeps its footer: that is where contact details live.
                title, lines, links = read_html(markup, keep_chrome=path == "/")
                if lines:
                    pages[path] = (title, lines)
                if not listed:  # no sitemap: discover pages by following links
                    for link in map(self.path, links):
                        if link and link not in seen:
                            seen.add(link)
                            waiting.append(link)
            time.sleep(self.pause)
        return pages, failed


def _without_repeats(pages: dict[str, tuple[str, list[str]]]) -> None:
    """Drop lines shown on most pages (banners, calls to action) from all but the home page:
    otherwise every page looks alike to the search."""
    if len(pages) < 6:
        return
    count = Counter(line for _, lines in pages.values() for line in set(lines))
    for path, (title, lines) in pages.items():
        if path != "/":
            pages[path] = (title, [x for x in lines if count[x] <= len(pages) / 2])


def _external_id(source_id: int, path: str) -> str:
    key = f"site:{source_id}:{path}"
    return key if len(key) <= 200 else f"site:{source_id}:#{hashlib.sha256(path.encode()).hexdigest()}"


def source_documents(db: Session, source: WebsiteSource) -> list[Document]:
    return list(
        db.scalars(
            select(Document).where(
                Document.tenant_id == source.tenant_id,
                Document.external_id.startswith(f"site:{source.id}:", autoescape=True),
            )
        )
    )


def sync(db: Session, source_id: int, progress: Callable[[], None] = lambda: None) -> None:
    source = db.get(WebsiteSource, source_id)
    if source is None or not source.is_active:
        return
    source.status = "running"
    db.commit()
    changed = removed = 0
    note = None
    try:
        crawler = Crawler(source.url, source.exclude_paths, source.max_pages)
        pages, failed = crawler.run(progress)
        if not pages:
            raise WebsiteError(
                "No readable text was found. The pages may be built by JavaScript only"
            )
        _without_repeats(pages)
        tenant = db.get(Tenant, source.tenant_id)
        keep = {_external_id(source_id, p) for p in failed}  # unreachable now, not gone
        for path, (title, lines) in pages.items():
            text = "\n".join(lines)
            keep.add(_external_id(source_id, path))
            if len(text) < 80:
                continue
            address = crawler.base + unquote(path)
            try:
                _, is_new = documents.upsert_text(
                    db, tenant, _external_id(source_id, path),
                    title or address, f"{title}\n{address}\n\n{text[:200_000]}",
                )
                changed += is_new
            except HTTPException as exc:  # the plan's limits
                note = str(exc.detail)
                break
            progress()
        if note is None:
            for document in source_documents(db, source):
                if document.external_id not in keep:
                    documents.delete(db, document, user_id=None)
                    removed += 1
        source.status = "failed" if note else "ok"
        source.last_error = note
        source.last_result = {
            "pages": len(pages), "changed": changed, "removed": removed, "failed": len(failed)
        }
    except (WebsiteError, HTTPException) as exc:
        db.rollback()
        source.status = "failed"
        source.last_error = str(getattr(exc, "detail", exc))
    source.last_synced_at = utcnow()
    db.commit()
    log.info("Website %s: %s %s", source.url, source.status, source.last_result)
