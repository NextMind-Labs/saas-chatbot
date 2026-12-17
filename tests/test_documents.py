import io

from tests.conftest import make_tenant, upload


def test_upload_list_get(client, tenant_a):
    r = upload(client, tenant_a)
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["status"] == "uploaded" and doc["original_filename"] == "policy.txt"

    r = client.get("/api/v1/documents", headers=tenant_a)
    assert [d["id"] for d in r.json()] == [doc["id"]]

    r = client.get(f"/api/v1/documents/{doc['id']}", headers=tenant_a)
    assert r.status_code == 200

    r = client.get(f"/api/v1/documents/{doc['id']}/download", headers=tenant_a)
    assert r.status_code == 200 and b"Refund policy" in r.content


def test_requires_auth(client):
    assert client.get("/api/v1/documents").status_code == 401
    r = client.post("/api/v1/documents", files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 401


def test_bad_uploads_rejected(client, tenant_a):
    r = client.post("/api/v1/documents", headers=tenant_a,
                    files={"file": ("virus.exe", b"MZ....", "application/octet-stream")})
    assert r.status_code == 415
    r = client.post("/api/v1/documents", headers=tenant_a,
                    files={"file": ("fake.pdf", b"not really a pdf", "application/pdf")})
    assert r.status_code == 400
    r = client.post("/api/v1/documents", headers=tenant_a,
                    files={"file": ("empty.txt", io.BytesIO(b""), "text/plain")})
    assert r.status_code == 400


def test_duplicate_upload_rejected(client, tenant_a):
    assert upload(client, tenant_a).status_code == 201
    r = upload(client, tenant_a, name="copy.txt")
    assert r.status_code == 409


def test_same_file_allowed_for_different_tenants(client, tenant_a, tenant_b):
    assert upload(client, tenant_a).status_code == 201
    assert upload(client, tenant_b).status_code == 201


def test_tenant_isolation(client, tenant_a, tenant_b):
    doc_id = upload(client, tenant_a).json()["id"]

    assert client.get("/api/v1/documents", headers=tenant_b).json() == []
    assert client.get(f"/api/v1/documents/{doc_id}", headers=tenant_b).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_id}/download", headers=tenant_b).status_code == 404
    assert client.post(f"/api/v1/documents/{doc_id}/process", headers=tenant_b).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=tenant_b).status_code == 404

    # still intact for its owner
    assert client.get(f"/api/v1/documents/{doc_id}", headers=tenant_a).status_code == 200


def test_member_cannot_upload_or_delete(client, tenant_a):
    r = client.post("/api/v1/users", headers=tenant_a, json={
        "name": "Member", "email": "member@alpha.com", "password": "Passw0rd123", "role": "member"})
    assert r.status_code == 201, r.text
    login = client.post("/api/v1/auth/login", json={
        "tenant_slug": "alpha", "email": "member@alpha.com", "password": "Passw0rd123"})
    member = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert upload(client, member).status_code == 403
    doc_id = upload(client, tenant_a).json()["id"]
    assert client.get(f"/api/v1/documents/{doc_id}", headers=member).status_code == 200
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=member).status_code == 403


def test_status_filter_validation(client, tenant_a):
    assert client.get("/api/v1/documents?status=bogus", headers=tenant_a).status_code == 400
    assert client.get("/api/v1/documents?status=indexed", headers=tenant_a).status_code == 200
