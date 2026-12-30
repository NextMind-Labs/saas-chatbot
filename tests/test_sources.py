"""Automatic website reading, against a real local web server."""
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import worker
from app.core.config import settings
from app.db.session import SessionLocal, utcnow
from app.models import Job, WebsiteSource
from app.services import vector_store, website
from tests.conftest import CALLS, drain

FILLER = "This sentence is here so that the page has enough readable text to be kept. "


def page(title, body):
    return (f"<html><head><title>{title}</title><script>var secretjs=1</script></head><body>"
            f"<nav>Menu Home Courses</nav><main><h1>{title}</h1><div><span>16 lectures</span>"
            f"<span>750 EGP</span></div><p>{body} {FILLER}</p></main>"
            f"<footer>Call 0100</footer></body></html>")


@pytest.fixture()
def site(monkeypatch):
    monkeypatch.setattr(settings, "WEBHOOK_ALLOW_PRIVATE_NETWORKS", True)
    monkeypatch.setattr(website.Crawler.__init__, "__defaults__", (0,))
    pages = {
        "/": page("Home", '<a href="/courses">c</a><a href="/admin/x">a</a><a href="/news/1">n</a>'),
        "/courses": page("Courses", "Python course price is 750 EGP."),
        "/admin/x": page("Admin", "internal"),
        "/news/1": page("News", "party news"),
        "/robots.txt": "User-agent: *\nDisallow: /admin",
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = pages.get(self.path)
            status = body if isinstance(body, int) else 200 if body else 404
            data = body.encode() if isinstance(body, str) else b"x"
            self.send_response(status)
            kind = "text/plain" if self.path.endswith("txt") else "text/html; charset=utf-8"
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    pages["url"] = f"http://localhost:{server.server_port}"
    yield pages
    server.shutdown()


def add(client, headers, url, **extra):
    return client.post("/api/v1/sources/websites", headers=headers, json={"url": url, **extra})


def names(client, headers):
    return sorted(d["original_filename"] for d in client.get("/api/v1/documents", headers=headers).json())


def test_website_is_read_and_answers_questions(client, tenant_a, tenant_b, site):
    r = add(client, tenant_a, site["url"], exclude_paths=["news"])
    assert r.status_code == 201, r.text
    drain()
    source = client.get("/api/v1/sources/websites", headers=tenant_a).json()[0]
    assert source["status"] == "ok" and source["last_result"]["pages"] == 2
    assert names(client, tenant_a) == ["Courses", "Home"]  # robots.txt and exclusions hold
    assert names(client, tenant_b) == []
    client.post("/api/v1/chat", headers=tenant_a, json={"question": "python course price?"})
    prompt = CALLS["chat"][-1][-1]["content"]
    assert "16 lectures 750 EGP" in prompt and "/courses" in prompt
    assert "secretjs" not in prompt


def test_changes_and_removed_pages_are_followed(client, tenant_a, site):
    add(client, tenant_a, site["url"])
    drain()
    before = {d["original_filename"]: d["indexed_at"]
              for d in client.get("/api/v1/documents", headers=tenant_a).json()}
    site["/courses"] = page("Courses", "Python course price is now 900 EGP.")
    site["/"] = site["/"].replace('<a href="/news/1">n</a>', '<a href="/new">n</a>')
    site["/new"] = page("New page", "Fresh content.")
    del site["/news/1"]
    with SessionLocal() as db:
        db.query(WebsiteSource).update({"next_sync_at": utcnow() - timedelta(minutes=1)})
        db.commit()
    worker.schedule_websites()
    drain()
    after = {d["original_filename"]: d["indexed_at"]
             for d in client.get("/api/v1/documents", headers=tenant_a).json()}
    assert set(after) == {"Home", "Courses", "New page"}
    assert after["Courses"] != before["Courses"]


def test_temporary_errors_never_delete_knowledge(client, tenant_a, site):
    add(client, tenant_a, site["url"])
    drain()
    full = names(client, tenant_a)
    site["/courses"] = 500
    source_id = client.get("/api/v1/sources/websites", headers=tenant_a).json()[0]["id"]
    client.post(f"/api/v1/sources/websites/{source_id}/sync", headers=tenant_a)
    drain()
    assert names(client, tenant_a) == full
    for path in list(site):
        if path.startswith("/"):
            site[path] = 503
    client.post(f"/api/v1/sources/websites/{source_id}/sync", headers=tenant_a)
    drain()
    assert names(client, tenant_a) == full
    assert client.get("/api/v1/sources/websites", headers=tenant_a).json()[0]["status"] == "failed"


def test_removing_a_website_forgets_it(client, tenant_a, tenant_b, site):
    source_id = add(client, tenant_a, site["url"]).json()["id"]
    drain()
    url = f"/api/v1/sources/websites/{source_id}"
    assert client.delete(url, headers=tenant_b).status_code == 404
    assert client.delete(url, headers=tenant_a).status_code == 200
    assert names(client, tenant_a) == [] and vector_store.health()["points"] == 0


@pytest.mark.parametrize("url", ["ftp://x.com", "http://u:p@x.com", "javascript:alert(1)", "abcd"])
def test_bad_addresses_are_refused(client, tenant_a, url):
    assert add(client, tenant_a, url).status_code in (400, 422)


def test_internal_addresses_are_never_read(client, tenant_a):
    assert add(client, tenant_a, "http://127.0.0.1:8000").status_code == 201
    drain()
    source = client.get("/api/v1/sources/websites", headers=tenant_a).json()[0]
    assert source["status"] == "failed" and "private network" in source["last_error"]


def test_schedule_does_not_pile_up(client, tenant_a):
    add(client, tenant_a, "http://127.0.0.1:1")
    for _ in range(3):
        with SessionLocal() as db:
            db.query(WebsiteSource).update({"next_sync_at": utcnow()})
            db.commit()
        worker.schedule_websites()
    with SessionLocal() as db:
        assert db.query(Job).count() == 1


def test_sitemap_index_and_repeated_lines():
    pages = {f"/{i}": ("t", ["Same banner", f"Unique {i}"]) for i in range(6)}
    pages["/"] = ("Home", ["Same banner"])
    website._without_repeats(pages)
    assert pages["/3"][1] == ["Unique 3"] and pages["/"][1] == ["Same banner"]
