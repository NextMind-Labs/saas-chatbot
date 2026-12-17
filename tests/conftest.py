"""Test setup: SQLite in memory + embedded in-memory Qdrant + fake Ollama.
No Postgres, Docker, or Ollama needed. Run with:  pytest -v"""
import hashlib
import math
import os
import re
import tempfile

# Must be set BEFORE the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-pytest-0123456789"
os.environ["STORAGE_PATH"] = tempfile.mkdtemp(prefix="rag_tests_")
os.environ["QDRANT_URL"] = ":memory:"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.session import Base, get_db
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


def fake_chat(messages, temperature=None):
    CALLS["chat"].append(messages)
    return "According to the company documents, here is the answer [1]."


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    CALLS["chat"].clear()
    monkeypatch.setattr(ollama, "embed_texts", fake_embed)
    monkeypatch.setattr(ollama, "chat_completion", fake_chat)
    monkeypatch.setattr(settings, "RETRIEVAL_MIN_SCORE", 0.05)
    vector_store.reset_client()  # fresh in-memory Qdrant for every test
    yield
    vector_store.reset_client()


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    engine.dispose()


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
    return client.post(
        f"/api/v1/documents?process={'true' if process else 'false'}",
        headers=headers,
        files={"file": (name, content.encode("utf-8"), "text/plain")},
    )
