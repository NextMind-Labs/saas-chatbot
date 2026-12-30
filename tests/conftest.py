"""Test setup: temporary database + in-memory vectors + fake Ollama.
No Postgres or Ollama needed:  pytest
To run the same tests on PostgreSQL:  TEST_DATABASE_URL=postgresql+psycopg2://... pytest"""
import hashlib
import math
import os
import re
import tempfile

# Must be set BEFORE the app is imported.
_tmp = tempfile.mkdtemp(prefix="rag_tests_")
os.environ["APP_ENV"] = "development"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["JWT_SECRET_KEY"] = "test-key-for-pytest-0123456789-0123456789"
os.environ["STORAGE_PATH"] = _tmp
os.environ["QDRANT_URL"] = ":memory:"
os.environ["WORKER_IN_API"] = "false"
os.environ["WARM_UP_MODELS"] = "false"
os.environ["ALLOW_PUBLIC_REGISTRATION"] = "true"

import pytest
from fastapi.testclient import TestClient

from app import worker
from app.core.config import settings
from app.db.session import Base, engine
from app.main import app
from app.services import ollama, vector_store

DIM = 64
CALLS = {"chat": []}


def fake_embed(texts):
    vectors = []
    for text in texts:
        v = [0.0] * DIM
        for token in re.findall(r"\w+", text.lower()):
            v[int(hashlib.md5(token.encode()).hexdigest(), 16) % DIM] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        vectors.append([x / norm for x in v])
    return vectors


def fake_stream(messages, temperature=None, stats=None):
    CALLS["chat"].append(messages)
    yield "According to the company documents, "
    yield "here is the answer [1]."
    if stats is not None:
        stats.update(prompt_eval_count=100, eval_count=20, done_reason="stop")


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    CALLS["chat"].clear()
    monkeypatch.setattr(ollama, "embed_texts", fake_embed)
    monkeypatch.setattr(ollama, "chat_stream", fake_stream)
    monkeypatch.setattr(ollama, "is_loaded", lambda: True)
    monkeypatch.setattr(settings, "RETRIEVAL_MIN_SCORE", 0.05)
    vector_store.reset_client()  # fresh in-memory Qdrant for every test
    yield
    vector_store.reset_client()


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def drain():
    """Run the background worker until the queue is empty."""
    while worker.run_once():
        pass


def make_tenant(client, slug, email=None, password="Passw0rd123"):
    """Register a tenant and return auth headers for its owner."""
    email = email or f"owner@{slug}.com"
    r = client.post(
        "/api/v1/auth/register",
        json={
            "company_name": f"Company {slug}",
            "tenant_slug": slug,
            "owner_name": "Owner",
            "email": email,
            "password": password,
        },
    )
    assert r.status_code == 201, r.text
    r = client.post(
        "/api/v1/auth/login",
        json={"tenant_slug": slug, "email": email, "password": password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def tenant_a(client):
    return make_tenant(client, "alpha")


@pytest.fixture()
def tenant_b(client):
    return make_tenant(client, "bravo")


REFUND_TEXT = (
    "Refund policy. Customers can request a full refund within 30 days of purchase. "
    "Refunds are paid back to the original payment method within 5 business days. "
    "Digital products that were downloaded are not refundable."
)


def upload(client, headers, name="policy.txt", content=REFUND_TEXT, process=False):
    """With process=True the worker is run too, and the final document is returned."""
    response = client.post(
        f"/api/v1/documents?process={'true' if process else 'false'}",
        headers=headers,
        files={"file": (name, content.encode("utf-8"), "text/plain")},
    )
    if process and response.status_code == 201:
        assert response.json()["status"] == "queued"
        drain()
        return client.get(f"/api/v1/documents/{response.json()['id']}", headers=headers)
    return response
