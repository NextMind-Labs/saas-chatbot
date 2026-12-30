"""How a company connects: server API, website widget, webhooks."""
import json

import pytest

from app.services import ollama, vector_store, webhooks
from tests.conftest import CALLS, REFUND_TEXT, drain, upload

SITE = "https://shop.example.com"
QUESTION = "How many days do I have to request a refund?"


def make_key(client, headers, *scopes, **extra):
    r = client.post("/api/v1/api-keys", headers=headers,
                    json={"name": "server", "scopes": list(scopes) or ["chat"], **extra})
    assert r.status_code == 201, r.text
    return {"X-API-Key": r.json()["api_key"]}


def make_widget(client, headers, **extra):
    r = client.post("/api/v1/widgets", headers=headers, json={
        "name": "site", "title": "Support", "allowed_origins": [SITE], **extra})
    assert r.status_code == 201, r.text
    return r.json()


def open_session(client, widget, origin=SITE):
    return client.post(f"/api/v1/widget/{widget['public_key']}/session",
                       headers={"Origin": origin} if origin else {})


def events(response):
    out = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        out.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


# ---------------------------------------------------------------- server API

def test_api_chat(client, tenant_a):
    upload(client, tenant_a, process=True)
    key = make_key(client, tenant_a)
    r = client.post("/api/v1/integration/chat", headers=key, json={"question": QUESTION})
    assert r.status_code == 200 and r.json()["grounded"] is True


def test_api_conversations_are_private_per_end_user(client, tenant_a):
    upload(client, tenant_a, process=True)
    key = make_key(client, tenant_a)
    ask = lambda **body: client.post(  # noqa: E731
        "/api/v1/integration/chat", headers=key, json={"question": QUESTION, **body})
    cid = ask(user_id="customer-1").json()["conversation_id"]
    assert ask(user_id="customer-1", conversation_id=cid).status_code == 200
    assert ask(user_id="customer-2", conversation_id=cid).status_code == 404
    assert ask(conversation_id=cid).status_code == 404


def test_scopes_expiry_and_revocation(client, tenant_a):
    from datetime import timedelta

    from app.db.session import SessionLocal, utcnow
    from app.models import APIKey

    chat_only = make_key(client, tenant_a, "chat")
    body = {"external_id": "p-1", "title": "Product", "text": REFUND_TEXT}
    put = lambda key: client.put("/api/v1/integration/documents/text", headers=key, json=body)  # noqa: E731
    assert put(chat_only).status_code == 403
    assert put({"X-API-Key": "sk_live_nope.nope"}).status_code == 401
    writer = make_key(client, tenant_a, "documents:write", expires_in_days=1)
    assert put(writer).status_code == 202
    with SessionLocal() as db:
        db.query(APIKey).update({"expires_at": utcnow() - timedelta(days=1)})
        db.commit()
    assert put(writer).status_code == 401

    fresh = make_key(client, tenant_a, "documents:write")
    key_id = client.get("/api/v1/api-keys", headers=tenant_a).json()[0]["id"]
    client.delete(f"/api/v1/api-keys/{key_id}", headers=tenant_a)
    assert put(fresh).status_code == 401


def test_sync_records_by_external_id(client, tenant_a):
    key = make_key(client, tenant_a, "documents:write", "documents:read", "chat")
    url = "/api/v1/integration/documents/text"
    body = {"external_id": "sku-9", "title": "Blue shirt", "text": "Blue shirt price is 250 EGP."}
    first = client.put(url, headers=key, json=body)
    assert first.status_code == 202
    drain()
    assert client.put(url, headers=key, json=body).status_code == 200  # unchanged: not re-indexed

    body["text"] = "Blue shirt price is 199 EGP after discount."
    assert client.put(url, headers=key, json=body).json()["id"] == first.json()["id"]
    drain()
    client.post("/api/v1/integration/chat", headers=key, json={"question": "blue shirt price?"})
    prompt = CALLS["chat"][-1][-1]["content"]
    assert "199 EGP" in prompt and "250 EGP" not in prompt

    gone = client.delete("/api/v1/integration/documents?external_id=sku-9", headers=key)
    assert gone.status_code == 200 and vector_store.health()["points"] == 0


def test_two_records_may_hold_the_same_text(client, tenant_a):
    key = make_key(client, tenant_a, "documents:write")
    for external_id in ("a", "b"):
        r = client.put("/api/v1/integration/documents/text", headers=key, json={
            "external_id": external_id, "title": "Same", "text": REFUND_TEXT})
        assert r.status_code == 202


# ---------------------------------------------------------------- widget

def test_widget_conversation_streams(client, tenant_a):
    upload(client, tenant_a, process=True)
    widget = make_widget(client, tenant_a, show_sources=True)
    session = open_session(client, widget)
    assert session.headers["access-control-allow-origin"] == SITE
    headers = {"Origin": SITE, "Authorization": f"Bearer {session.json()['token']}"}
    r = client.post("/api/v1/widget/chat", headers=headers, json={"question": QUESTION})
    got = events(r)
    assert "".join(d["text"] for e, d in got if e == "token").endswith("answer [1].")
    name, done = got[-1]
    assert name == "done" and done["sources"] == [
        {"index": 1, "filename": "policy.txt", "page": None}]
    assert "model" not in done and "snippet" not in r.text

    other = open_session(client, widget).json()["token"]
    stolen = client.post(
        "/api/v1/widget/chat",
        headers={"Origin": SITE, "Authorization": f"Bearer {other}"},
        json={"question": "hi there", "conversation_id": done["conversation_id"]})
    assert stolen.status_code == 404


def test_widget_only_works_on_allowed_sites(client, tenant_a):
    widget = make_widget(client, tenant_a)
    assert open_session(client, widget).status_code == 200
    assert open_session(client, widget, "https://evil.example").status_code == 403
    assert open_session(client, widget, "https://shop.example.com.evil.example").status_code == 403
    assert open_session(client, widget, None).status_code == 403


def test_disabled_widget_stops_live_sessions(client, tenant_a):
    widget = make_widget(client, tenant_a)
    token = open_session(client, widget).json()["token"]
    body = {k: widget[k] for k in ("name", "title", "allowed_origins", "color", "show_sources")}
    client.put(f"/api/v1/widgets/{widget['id']}", headers=tenant_a,
               json={**body, "is_active": False})
    r = client.post("/api/v1/widget/chat", json={"question": "hello"},
                    headers={"Origin": SITE, "Authorization": f"Bearer {token}"})
    assert r.status_code == 404


@pytest.mark.parametrize("origin", ["*", "example.com", "https://*.example.com",
                                    "https://example.com/page", "javascript:alert(1)"])
def test_bad_origins_are_refused(client, tenant_a, origin):
    r = client.post("/api/v1/widgets", headers=tenant_a, json={
        "name": "site", "title": "Support", "allowed_origins": [origin]})
    assert r.status_code == 422


def test_widgets_and_visitors_are_tenant_scoped(client, tenant_a, tenant_b):
    widget = make_widget(client, tenant_a)
    assert client.get("/api/v1/widgets", headers=tenant_b).json() == []
    assert client.delete(f"/api/v1/widgets/{widget['id']}", headers=tenant_b).status_code == 404


# ---------------------------------------------------------------- webhooks

@pytest.mark.parametrize("url", [
    "http://example.com/hook", "https://127.0.0.1/hook", "https://10.0.0.5/hook",
    "https://169.254.169.254/latest/meta-data", "https://[::1]/x", "https://localhost/x",
    "https://[::ffff:127.0.0.1]/x", "https://user:pw@example.com/x",
])
def test_webhook_cannot_target_internal_addresses(client, tenant_a, url):
    r = client.post("/api/v1/webhooks", headers=tenant_a,
                    json={"url": url, "events": ["document.indexed"]})
    assert r.status_code == 400, r.text


def test_webhook_events_are_queued_and_sent(client, tenant_a, monkeypatch):
    sent = []
    monkeypatch.setattr(webhooks, "_public_address", lambda host, port: "203.0.113.5")
    monkeypatch.setattr(webhooks, "deliver", lambda e, payload: sent.append(payload) or 200)
    r = client.post("/api/v1/webhooks", headers=tenant_a, json={
        "url": "https://crm.example.com/hook",
        "events": ["document.indexed", "question.unanswered"]})
    assert r.status_code == 201 and r.json()["secret"].startswith("whsec_")
    client.post("/api/v1/chat", headers=tenant_a, json={"question": "Do you ship to Mars?"})
    upload(client, tenant_a, process=True)
    drain()
    assert [p["type"] for p in sent] == ["question.unanswered", "document.indexed"]
    assert sent[0]["data"]["question"] == "Do you ship to Mars?"


# ---------------------------------------------------------------- chat behaviour

def ask(client, headers, question, **extra):
    return client.post("/api/v1/chat", headers=headers, json={"question": question, **extra})


def test_repeated_question_is_answered_from_cache_until_documents_change(client, tenant_a):
    upload(client, tenant_a, process=True)
    assert ask(client, tenant_a, QUESTION).json()["cached"] is False
    assert ask(client, tenant_a, QUESTION).json()["cached"] is True
    assert len(CALLS["chat"]) == 1
    upload(client, tenant_a, "new.txt", "Refund days are now 60 for all customers.", process=True)
    assert ask(client, tenant_a, QUESTION).json()["cached"] is False


def test_greetings_do_not_wait_for_the_model(client, tenant_a):
    for text in ("السلام عليكم", "أهلًا", "Hello!", "شكراً"):
        r = ask(client, tenant_a, text).json()
        assert r["answer"] and "مستندات" not in r["answer"]
    assert CALLS["chat"] == []
    assert client.get("/api/v1/insights/unanswered", headers=tenant_a).json() == []


def test_unanswered_questions_report(client, tenant_a, tenant_b):
    ask(client, tenant_a, "Do you ship to Mars?")
    rows = client.get("/api/v1/insights/unanswered", headers=tenant_a).json()
    assert [r["question"] for r in rows] == ["Do you ship to Mars?"]
    assert client.get("/api/v1/insights/unanswered", headers=tenant_b).json() == []


def test_failed_answers_are_not_charged(client, tenant_a, monkeypatch):
    def boom(texts):
        raise ollama.AIServiceError("down")

    monkeypatch.setattr(ollama, "embed_texts", boom)
    assert ask(client, tenant_a, "anything").status_code == 503
    r = client.get("/api/v1/insights/overview", headers=tenant_a)
    assert r.json()["messages_this_month"] == 0


def test_busy_server_says_so(client, tenant_a, monkeypatch):
    upload(client, tenant_a, process=True)
    monkeypatch.setattr(ollama, "gate", ollama._Gate(1, 0))
    with ollama.gate.slot(1):
        r = ask(client, tenant_a, QUESTION)
    assert r.status_code == 503 and r.headers["Retry-After"]
    assert ask(client, tenant_a, QUESTION).status_code == 200  # the slot was released


def test_feedback(client, tenant_a, tenant_b):
    upload(client, tenant_a, process=True)
    mid = ask(client, tenant_a, QUESTION).json()["message_id"]
    url = f"/api/v1/chat/messages/{mid}/feedback"
    assert client.post(url, headers=tenant_b, json={"value": 1}).status_code == 404
    assert client.post(url, headers=tenant_a, json={"value": -1}).status_code == 200
    assert client.get("/api/v1/insights/overview", headers=tenant_a).json()["feedback_down"] == 1


def test_colleagues_dashboard_chats_stay_private(client, tenant_a):
    ask(client, tenant_a, "private question")
    assert client.get("/api/v1/insights/conversations", headers=tenant_a).json() == []


def test_visitor_leaving_mid_answer_frees_the_model(client, tenant_a, monkeypatch):
    import asyncio

    from app.db.session import SessionLocal
    from app.models import Message, Tenant
    from app.services import chat

    upload(client, tenant_a, process=True)
    stopped = []

    def endless(messages, temperature=None, stats=None):
        try:
            while True:
                yield "word "
        finally:
            stopped.append(True)

    monkeypatch.setattr(ollama, "chat_stream", endless)
    with SessionLocal() as db:
        actor = chat.Actor(tenant_id=db.query(Tenant).one().id, channel="api")
        response = chat.sse(chat.prepare(db, actor, QUESTION))

    async def visit():
        sent = 0

        async def send(message):
            nonlocal sent
            sent += 1
            if sent > 10:
                raise OSError("connection closed")

        await response({"type": "http", "asgi": {"spec_version": "2.4"}}, None, send)

    with pytest.raises(Exception):
        asyncio.run(visit())
    assert stopped == [True]
    with ollama.gate.slot(0.1):  # free again at once
        pass
    with SessionLocal() as db:   # what was written so far is kept
        assert db.query(Message).filter_by(role="assistant").one().content.endswith("…")


def test_local_install_shows_the_real_reason_but_production_does_not(
    client, tenant_a, monkeypatch
):
    from app.core.config import settings

    def missing(texts):
        raise ollama.AIServiceError("Model 'x:1b' is not installed. Run: ollama pull x:1b")

    monkeypatch.setattr(ollama, "embed_texts", missing)
    ask_stream = lambda q: events(client.post(  # noqa: E731
        "/api/v1/chat/stream", headers=tenant_a, json={"question": q}))[-1]
    name, data = ask_stream("one?")
    assert name == "error" and "x:1b" in data["reason"]
    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert "reason" not in ask_stream("two?")[1]
