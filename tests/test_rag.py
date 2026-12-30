from app.services import vector_store
from tests.conftest import CALLS, drain, fake_embed, make_tenant, upload


def ask(client, headers, question, **extra):
    return client.post("/api/v1/chat", headers=headers, json={"question": question, **extra})


def test_ingestion_indexes_document(client, tenant_a):
    doc = upload(client, tenant_a, process=True).json()
    assert doc["status"] == "indexed", doc
    assert doc["chunk_count"] >= 1 and doc["error_message"] is None


def test_reprocess_is_idempotent(client, tenant_a):
    doc = upload(client, tenant_a, process=True).json()
    queued = client.post(f"/api/v1/documents/{doc['id']}/process", headers=tenant_a)
    assert queued.status_code == 202 and queued.json()["status"] == "queued"
    drain()
    again = client.get(f"/api/v1/documents/{doc['id']}", headers=tenant_a).json()
    assert again["status"] == "indexed" and again["chunk_count"] == doc["chunk_count"]
    assert vector_store.health()["points"] == doc["chunk_count"]


def test_chat_answers_from_documents_with_citations(client, tenant_a):
    upload(client, tenant_a, process=True)
    r = ask(client, tenant_a, "How many days do I have to request a refund?")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["grounded"] is True
    assert body["sources"][0]["filename"] == "policy.txt"
    assert body["sources"][0]["cited"] is True       # fake LLM answers with [1]
    # the retrieved text really was put in front of the model
    last_user_msg = CALLS["chat"][-1][-1]["content"]
    assert "30 days" in last_user_msg and "CONTEXT:" in last_user_msg


def test_chat_without_documents_does_not_call_llm(client, tenant_a):
    r = ask(client, tenant_a, "What is the refund policy?")
    assert r.status_code == 200
    assert r.json()["grounded"] is False and r.json()["sources"] == []
    assert CALLS["chat"] == []


def test_arabic_fallback_message(client, tenant_a):
    r = ask(client, tenant_a, "ايه سياسة الاسترجاع؟")
    assert "مستندات" in r.json()["answer"]


def test_chat_tenant_isolation(client, tenant_a, tenant_b):
    upload(client, tenant_a, process=True)
    r = ask(client, tenant_b, "How many days do I have to request a refund?")
    assert r.json()["grounded"] is False and r.json()["sources"] == []
    assert CALLS["chat"] == []   # nothing from tenant A ever reached tenant B's prompt


def test_vector_search_is_tenant_filtered(client, tenant_a, tenant_b):
    upload(client, tenant_a, process=True)
    vec = fake_embed(["refund 30 days"])[0]
    assert vector_store.search(tenant_id=999, vector=vec, top_k=5) == []
    tenant_a_id = client.get("/api/v1/tenants/me", headers=tenant_a).json()["id"]
    assert len(vector_store.search(tenant_id=tenant_a_id, vector=vec, top_k=5)) >= 1


def test_conversation_history_is_sent_to_the_model(client, tenant_a):
    upload(client, tenant_a, process=True)
    first = ask(client, tenant_a, "How many days do I have to request a refund?").json()
    cid = first["conversation_id"]
    ask(client, tenant_a, "And how long until my refund is paid back?", conversation_id=cid)

    roles = [m["role"] for m in CALLS["chat"][-1]]
    assert roles == ["system", "user", "assistant", "user"]

    msgs = client.get(f"/api/v1/chat/conversations/{cid}/messages", headers=tenant_a).json()
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert msgs[1]["sources"][0]["filename"] == "policy.txt"


def test_conversations_are_private(client, tenant_a, tenant_b):
    upload(client, tenant_a, process=True)
    cid = ask(client, tenant_a, "refund days?").json()["conversation_id"]

    assert client.get(f"/api/v1/chat/conversations/{cid}/messages", headers=tenant_b).status_code == 404
    assert ask(client, tenant_b, "hello there", conversation_id=cid).status_code == 404
    assert client.delete(f"/api/v1/chat/conversations/{cid}", headers=tenant_b).status_code == 404
    assert client.get("/api/v1/chat/conversations", headers=tenant_b).json() == []
    assert len(client.get("/api/v1/chat/conversations", headers=tenant_a).json()) == 1


def test_delete_document_removes_its_knowledge(client, tenant_a):
    doc = upload(client, tenant_a, process=True).json()
    assert client.delete(f"/api/v1/documents/{doc['id']}", headers=tenant_a).status_code == 200
    r = ask(client, tenant_a, "How many days do I have to request a refund?")
    assert r.json()["grounded"] is False
    assert vector_store.health()["points"] == 0


def test_chat_validation(client, tenant_a):
    assert ask(client, tenant_a, "   ").status_code == 422
    assert ask(client, tenant_a, "x" * 2001).status_code == 422
    assert ask(client, tenant_a, "ok", top_k=0).status_code == 422
    assert client.post("/api/v1/chat", json={"question": "hi"}).status_code == 401


def test_ollama_down_returns_503_and_retries_the_document(client, tenant_a, monkeypatch):
    from app.services import ollama

    def boom(texts):
        raise ollama.AIServiceError("Cannot reach Ollama")

    monkeypatch.setattr(ollama, "embed_texts", boom)

    doc = upload(client, tenant_a, process=True).json()
    assert doc["status"] == "queued" and "Ollama" in doc["error_message"]  # will retry
    r = ask(client, tenant_a, "anything")
    assert r.status_code == 503
    assert "Ollama" not in r.text   # internals are logged, never sent to users
