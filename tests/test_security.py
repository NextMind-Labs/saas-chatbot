import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.security import create_widget_token
from tests.conftest import make_tenant, upload

PASSWORD = "Passw0rd123"
GOOD = dict(
    _env_file=None,
    APP_ENV="production",
    DEBUG=False,
    DATABASE_URL="postgresql+psycopg2://u:x9@localhost/db",
    JWT_SECRET_KEY="k7Qz" * 12,
    PUBLIC_BASE_URL="https://chat.example.com",
    CORS_ORIGINS="",
)


def login(client, slug, email, password=PASSWORD):
    return client.post(
        "/api/v1/auth/login", json={"tenant_slug": slug, "email": email, "password": password}
    )


def add_user(client, headers, email, role="member"):
    r = client.post(
        "/api/v1/users", headers=headers,
        json={"name": "Someone", "email": email, "password": PASSWORD, "role": role},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def bearer(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_good_production_config_starts():
    assert Settings(**GOOD).is_production


@pytest.mark.parametrize("bad", [
    {"DEBUG": True},
    {"JWT_SECRET_KEY": "short"},
    {"JWT_SECRET_KEY": "CHANGE_ME_TO_A_LONG_RANDOM_STRING_PLEASE"},
    {"PUBLIC_BASE_URL": "http://chat.example.com"},
    {"CORS_ORIGINS": "*"},
])
def test_unsafe_production_config_refuses_to_start(bad):
    with pytest.raises(ValidationError):
        Settings(**{**GOOD, **bad})


def test_login_is_locked_after_too_many_attempts(client, tenant_a):
    for _ in range(settings.LOGIN_MAX_ATTEMPTS - 1):  # the fixture logged in once already
        assert login(client, "alpha", "owner@alpha.com", "wrong-password").status_code == 401
    r = login(client, "alpha", "owner@alpha.com")
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_login_error_does_not_reveal_which_part_was_wrong(client, tenant_a):
    replies = {
        login(client, "alpha", "owner@alpha.com", "wrong-password").text,
        login(client, "alpha", "nobody@alpha.com").text,
        login(client, "no-such-company", "owner@alpha.com").text,
    }
    assert len(replies) == 1


def test_password_change_signs_out_old_sessions(client, tenant_a):
    r = client.post("/api/v1/auth/change-password", headers=tenant_a,
                    json={"current_password": PASSWORD, "new_password": "NewPassw0rd456"})
    assert r.status_code == 200
    assert client.get("/api/v1/tenants/me", headers=tenant_a).status_code == 401
    assert client.get("/api/v1/tenants/me", headers=bearer(r)).status_code == 200


def test_suspended_user_loses_access_at_once(client, tenant_a):
    user_id = add_user(client, tenant_a, "m@alpha.com")
    member = bearer(login(client, "alpha", "m@alpha.com"))
    assert client.get("/api/v1/users/me", headers=member).status_code == 200
    r = client.patch(f"/api/v1/users/{user_id}", headers=tenant_a, json={"is_active": False})
    assert r.status_code == 200
    assert client.get("/api/v1/users/me", headers=member).status_code == 401


def test_admin_cannot_escalate(client, tenant_a):
    add_user(client, tenant_a, "admin@alpha.com", "admin")
    member_id = add_user(client, tenant_a, "m@alpha.com")
    admin = bearer(login(client, "alpha", "admin@alpha.com"))
    owner_id = client.get("/api/v1/users/me", headers=tenant_a).json()["id"]
    patch = lambda uid, body: client.patch(f"/api/v1/users/{uid}", headers=admin, json=body)  # noqa: E731
    assert patch(member_id, {"role": "admin"}).status_code == 403
    assert patch(owner_id, {"is_active": False}).status_code == 403
    assert patch(owner_id, {"new_password": "Hijacked12345"}).status_code == 403


def test_users_of_other_tenants_are_invisible(client, tenant_a, tenant_b):
    user_id = add_user(client, tenant_a, "m@alpha.com")
    r = client.patch(f"/api/v1/users/{user_id}", headers=tenant_b, json={"is_active": False})
    assert r.status_code == 404


def test_widget_token_is_not_a_login(client, tenant_a):
    fake = {"Authorization": f"Bearer {create_widget_token(1, '1')}"}
    assert client.get("/api/v1/users/me", headers=fake).status_code == 401


def test_registration_can_be_closed(client, monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_PUBLIC_REGISTRATION", False)
    r = client.post("/api/v1/auth/register", json={
        "company_name": "X Co", "tenant_slug": "x-co", "owner_name": "Me",
        "email": "a@x.com", "password": PASSWORD})
    assert r.status_code == 403


def test_document_and_message_limits(client, tenant_a):
    from app.db.session import SessionLocal
    from app.models import Tenant

    with SessionLocal() as db:
        tenant = db.query(Tenant).one()
        tenant.max_documents, tenant.monthly_messages = 1, 2
        db.commit()
    assert upload(client, tenant_a).status_code == 201
    assert upload(client, tenant_a, "b.txt", "Another file " * 5).status_code == 403

    codes = [
        client.post("/api/v1/chat", headers=tenant_a, json={"question": f"q{i}?"}).status_code
        for i in range(3)
    ]
    assert codes == [200, 200, 429]


def test_security_headers_and_body_limit(client):
    r = client.get("/app/")
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY" and r.headers["x-request-id"]
    big = client.post("/api/v1/auth/login", content=b"x" * 300_000)
    assert big.status_code == 413


def test_audit_log_is_kept_per_tenant(client, tenant_a, tenant_b):
    upload(client, tenant_a)
    actions = lambda h: [  # noqa: E731
        a["action"] for a in client.get("/api/v1/insights/audit-logs", headers=h).json()]
    assert "document.uploaded" in actions(tenant_a)
    assert "document.uploaded" not in actions(tenant_b)


def test_tenant_slug_taken(client, tenant_a):
    with pytest.raises(AssertionError, match="already exists"):
        make_tenant(client, "alpha")


def test_pages_only_allow_their_own_inline_scripts(client):
    import base64
    import hashlib
    import re

    for path in ("/", "/en/", "/login/", "/app/", "/app/connect/"):
        page = client.get(path)
        assert page.status_code == 200, path
        policy = page.headers["content-security-policy"]
        assert "unsafe-inline" not in policy
        inline = re.findall(r"<script(?![^>]*\ssrc=)[^>]*>(.*?)</script>", page.text, re.S)
        assert inline
        for body in filter(None, inline):
            digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
            assert f"'sha256-{digest}'" in policy
        assert not re.search(r'\sstyle="|<style', page.text)  # style-src is 'self' only


def test_site_does_not_shadow_the_api_or_leak_files(client):
    assert client.get("/api/v1/health").json()["status"] == "healthy"
    assert client.get("/api/v1/nope").status_code == 404
    assert client.get("/no-such-page/").status_code == 404
    assert client.get("/..%2f..%2f.env").status_code == 404
    assert client.get("/widget.js").headers["cross-origin-resource-policy"] == "cross-origin"
