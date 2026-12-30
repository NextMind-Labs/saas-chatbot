from datetime import timedelta

from sqlalchemy import select

from app.models import IngestionJob
from app.services import jobs, ollama
from tests.conftest import drain_jobs, fake_embed, make_tenant, upload


def ask(client, headers, question):
    return client.post("/api/v1/chat", headers=headers, json={"question": question})


def get_doc(client, headers, doc_id):
    return client.get(f"/api/v1/documents/{doc_id}", headers=headers).json()


def list_jobs(client, headers, **params):
    return client.get("/api/v1/jobs", headers=headers, params=params).json()


def test_upload_returns_immediately_with_a_queued_job(client, tenant_a):
    r = upload(client, tenant_a, process=True, drain=False)
    assert r.status_code == 201 and r.json()["status"] == "queued"

    overview = client.get("/api/v1/jobs/overview", headers=tenant_a).json()
    assert overview["counts"]["queued"] == 1
    assert overview["oldest_queued_age_seconds"] is not None

    # nothing is searchable until a worker has run
    assert ask(client, tenant_a, "How many days for a refund?").json()["grounded"] is False


def test_process_false_only_stores_the_file(client, tenant_a):
    r = upload(client, tenant_a, process=False)
    assert r.json()["status"] == "uploaded"
    assert list_jobs(client, tenant_a) == []


def test_worker_indexes_the_document(client, tenant_a):
    doc_id = upload(client, tenant_a, process=True, drain=False).json()["id"]
    assert drain_jobs(client) == 1

    doc = get_doc(client, tenant_a, doc_id)
    assert doc["status"] == "indexed" and doc["chunk_count"] >= 1
    job = list_jobs(client, tenant_a)[0]
    assert job["status"] == "succeeded" and job["attempts"] == 1

    assert ask(client, tenant_a, "How many days for a refund?").json()["grounded"] is True
    assert drain_jobs(client) == 0   # queue is empty now


def test_transient_failure_is_retried_then_succeeds(client, tenant_a, monkeypatch):
    attempts = {"n": 0}

    def flaky(texts):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise ollama.AIServiceError("Cannot reach Ollama")
        return fake_embed(texts)

    monkeypatch.setattr(ollama, "embed_texts", flaky)
    doc_id = upload(client, tenant_a, process=True, drain=False).json()["id"]

    # first attempt fails -> back to "queued" with an explanation
    with client.session_factory() as db:
        assert jobs.process_next_job(db, "w1") is True
    doc = get_doc(client, tenant_a, doc_id)
    assert doc["status"] == "queued" and "Retrying" in doc["error_message"]

    drain_jobs(client)
    assert get_doc(client, tenant_a, doc_id)["status"] == "indexed"
    job = list_jobs(client, tenant_a, document_id=doc_id)[0]
    assert job["status"] == "succeeded" and job["attempts"] == 3


def test_retries_are_limited_then_document_fails(client, tenant_a, monkeypatch):
    def down(texts):
        raise ollama.AIServiceError("Cannot reach Ollama")

    monkeypatch.setattr(ollama, "embed_texts", down)
    doc_id = upload(client, tenant_a, process=True, drain=False).json()["id"]
    drain_jobs(client)

    doc = get_doc(client, tenant_a, doc_id)
    assert doc["status"] == "failed" and "Ollama" in doc["error_message"]
    job = list_jobs(client, tenant_a)[0]
    assert job["status"] == "failed" and job["attempts"] == job["max_attempts"] == 3


def test_permanent_error_is_not_retried(client, tenant_a):
    doc_id = upload(client, tenant_a, name="blank.txt", content="   \n  ",
                    process=True, drain=False).json()["id"]
    drain_jobs(client)

    doc = get_doc(client, tenant_a, doc_id)
    assert doc["status"] == "failed" and "No extractable text" in doc["error_message"]
    assert list_jobs(client, tenant_a)[0]["attempts"] == 1


def test_enqueue_is_idempotent_and_force_supersedes(client, tenant_a):
    doc_id = upload(client, tenant_a, process=True, drain=False).json()["id"]
    url = f"/api/v1/documents/{doc_id}/process"

    assert client.post(url, headers=tenant_a).status_code == 202
    assert len(list_jobs(client, tenant_a, document_id=doc_id)) == 1    # reused, not duplicated

    assert client.post(url + "?force=true", headers=tenant_a).status_code == 202
    all_jobs = list_jobs(client, tenant_a, document_id=doc_id)
    assert len(all_jobs) == 2
    assert [j["status"] for j in all_jobs] == ["queued", "failed"]      # newest first
    assert "Superseded" in all_jobs[1]["last_error"]

    assert drain_jobs(client) == 1
    assert get_doc(client, tenant_a, doc_id)["status"] == "indexed"


def test_stale_running_job_is_recovered(client, tenant_a):
    doc_id = upload(client, tenant_a, process=True, drain=False).json()["id"]

    with client.session_factory() as db:
        job = db.scalar(select(IngestionJob))
        job.status = "running"
        job.attempts = 1
        job.locked_by = "dead-worker"
        job.locked_at = jobs.utcnow() - timedelta(hours=2)
        db.commit()
        assert jobs.requeue_stale_jobs(db) == 1

    drain_jobs(client)
    assert get_doc(client, tenant_a, doc_id)["status"] == "indexed"


def test_recent_running_job_is_left_alone(client, tenant_a):
    upload(client, tenant_a, process=True, drain=False)
    with client.session_factory() as db:
        job = db.scalar(select(IngestionJob))
        job.status = "running"
        job.locked_by = "busy-worker"
        job.locked_at = jobs.utcnow()
        db.commit()
        assert jobs.requeue_stale_jobs(db) == 0


def test_deleting_a_document_removes_its_jobs(client, tenant_a):
    doc_id = upload(client, tenant_a, process=True, drain=False).json()["id"]
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=tenant_a).status_code == 200
    assert list_jobs(client, tenant_a) == []
    assert drain_jobs(client) == 0


def test_job_for_a_missing_document_fails_cleanly(client, tenant_a):
    tenant_id = client.get("/api/v1/tenants/me", headers=tenant_a).json()["id"]
    with client.session_factory() as db:
        db.add(IngestionJob(tenant_id=tenant_id, document_id=9999, status="queued",
                            attempts=0, max_attempts=3, run_at=jobs.utcnow()))
        db.commit()

    assert drain_jobs(client) == 1
    job = list_jobs(client, tenant_a)[0]
    assert job["status"] == "failed" and "no longer exists" in job["last_error"]


def test_retry_endpoint_requeues_a_failed_job(client, tenant_a, monkeypatch):
    def down(texts):
        raise ollama.AIServiceError("Cannot reach Ollama")

    monkeypatch.setattr(ollama, "embed_texts", down)
    doc_id = upload(client, tenant_a, process=True, drain=False).json()["id"]
    drain_jobs(client)
    failed = list_jobs(client, tenant_a)[0]
    assert failed["status"] == "failed"

    monkeypatch.setattr(ollama, "embed_texts", fake_embed)          # Ollama is back
    r = client.post(f"/api/v1/jobs/{failed['id']}/retry", headers=tenant_a)
    assert r.status_code == 202 and r.json()["status"] == "queued"
    drain_jobs(client)
    assert get_doc(client, tenant_a, doc_id)["status"] == "indexed"

    # a job that is not failed cannot be "retried"
    done = list_jobs(client, tenant_a)[0]
    assert client.post(f"/api/v1/jobs/{done['id']}/retry", headers=tenant_a).status_code == 409


def test_jobs_are_tenant_isolated_and_admin_only(client, tenant_a, tenant_b):
    upload(client, tenant_a, process=True, drain=False)
    job_id = list_jobs(client, tenant_a)[0]["id"]

    assert list_jobs(client, tenant_b) == []
    assert client.get(f"/api/v1/jobs/{job_id}", headers=tenant_b).status_code == 404
    assert client.post(f"/api/v1/jobs/{job_id}/retry", headers=tenant_b).status_code == 404
    assert client.get("/api/v1/jobs/overview", headers=tenant_b).json()["counts"]["queued"] == 0

    client.post("/api/v1/users", headers=tenant_a, json={
        "name": "Member", "email": "member@alpha.com", "password": "Passw0rd123", "role": "member"})
    login = client.post("/api/v1/auth/login", json={
        "tenant_slug": "alpha", "email": "member@alpha.com", "password": "Passw0rd123"})
    member = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/v1/jobs", headers=member).status_code == 403


def test_a_worker_cannot_claim_a_job_twice(client, tenant_a):
    upload(client, tenant_a, process=True, drain=False)
    with client.session_factory() as db1, client.session_factory() as db2:
        first = jobs.claim_next_job(db1, "worker-1")
        second = jobs.claim_next_job(db2, "worker-2")
    assert first is not None and second is None
