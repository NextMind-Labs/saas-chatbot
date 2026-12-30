import time

from app.core import totp
from app.db.session import SessionLocal
from app.models import QAEntry
from app.services import rag, vector_store
from tests.conftest import CALLS, drain, upload
from tests.test_integration import SITE, events, make_widget, open_session
from tests.test_security import PASSWORD, bearer, login


def ask(client, headers, question):
    return client.post("/api/v1/chat", headers=headers, json={"question": question}).json()


def visitor(client, widget):
    return {"Origin": SITE, "Authorization": f"Bearer {open_session(client, widget).json()['token']}"}


def test_answering_a_question_teaches_the_assistant(client, tenant_a, tenant_b):
    for _ in range(2):  # two people ask the same thing
        assert ask(client, tenant_a, "Do you ship to Mars?")["grounded"] is False
    missing = client.get("/api/v1/insights/unanswered", headers=tenant_a).json()
    assert len(missing) == 2
    body = {"question": "Do you ship to Mars?", "answer": "Yes, every Friday.",
            "message_id": missing[0]["message_id"]}
    entry = client.post("/api/v1/answers", headers=tenant_a, json=body)
    assert entry.status_code == 201, entry.text
    drain()
    assert client.get("/api/v1/insights/unanswered", headers=tenant_a).json() == []
    assert ask(client, tenant_a, "Do you ship to Mars?")["grounded"] is True
    assert "every Friday" in CALLS["chat"][-1][-1]["content"]

    url = f"/api/v1/answers/{entry.json()['id']}"
    assert client.delete(url, headers=tenant_b).status_code == 404
    assert client.get("/api/v1/answers", headers=tenant_b).json() == []
    client.put(url, headers=tenant_a, json={**body, "answer": "Only on Mondays."})
    drain()
    ask(client, tenant_a, "ship to Mars when?")
    assert "Mondays" in CALLS["chat"][-1][-1]["content"]
    assert client.delete(url, headers=tenant_a).status_code == 200
    assert vector_store.health()["points"] == 0


def test_deleting_the_document_removes_the_answer(client, tenant_a):
    client.post("/api/v1/answers", headers=tenant_a, json={"question": "Any?", "answer": "Yes ok"})
    doc = client.get("/api/v1/documents", headers=tenant_a).json()[0]
    client.delete(f"/api/v1/documents/{doc['id']}", headers=tenant_a)
    with SessionLocal() as db:
        assert db.query(QAEntry).count() == 0


def test_dismissing_a_question(client, tenant_a, tenant_b):
    ask(client, tenant_a, "asdf qwer?")
    mid = client.get("/api/v1/insights/unanswered", headers=tenant_a).json()[0]["message_id"]
    assert client.post(f"/api/v1/answers/dismiss/{mid}", headers=tenant_b).status_code == 404
    assert client.post(f"/api/v1/answers/dismiss/{mid}", headers=tenant_a).status_code == 200
    assert client.get("/api/v1/insights/unanswered", headers=tenant_a).json() == []


def test_visitor_leaves_contact_details(client, tenant_a, tenant_b):
    widget = make_widget(client, tenant_a, starters=["Prices?"])
    config = client.get(f"/api/v1/widget/{widget['public_key']}/config").json()
    assert config["starters"] == ["Prices?"] and config["collect_leads"] is True
    who = visitor(client, widget)
    done = events(client.post("/api/v1/widget/chat", headers=who, json={"question": "Mars?"}))[-1][1]
    lead = {"name": "Mona", "contact": "01000000000", "note": "Mars?",
            "conversation_id": done["conversation_id"]}
    assert client.post("/api/v1/widget/lead", json=lead).status_code == 401
    stranger = visitor(client, widget)
    assert client.post("/api/v1/widget/lead", headers=stranger, json=lead).status_code == 404
    codes = [client.post("/api/v1/widget/lead", headers=who, json=lead).status_code for _ in range(4)]
    assert codes == [201, 201, 201, 429]
    rows = client.get("/api/v1/leads", headers=tenant_a).json()
    assert len(rows) == 3 and rows[0]["name"] == "Mona"
    assert client.get("/api/v1/leads", headers=tenant_b).json() == []
    url = f"/api/v1/leads/{rows[0]['id']}"
    assert client.patch(url, headers=tenant_b, json={"is_done": True}).status_code == 404
    assert client.patch(url, headers=tenant_a, json={"is_done": True}).json()["is_done"] is True
    assert client.get("/api/v1/insights/overview", headers=tenant_a).json()["new_leads"] == 2
    assert client.delete(url, headers=tenant_a).status_code == 200


def test_visitor_feedback_only_on_own_messages(client, tenant_a):
    widget = make_widget(client, tenant_a)
    who = visitor(client, widget)
    done = events(client.post("/api/v1/widget/chat", headers=who, json={"question": "Mars?"}))[-1][1]
    body = {"message_id": done["message_id"], "value": 1}
    stranger = visitor(client, widget)
    assert client.post("/api/v1/widget/feedback", headers=stranger, json=body).status_code == 404
    assert client.post("/api/v1/widget/feedback", headers=who, json=body).status_code == 200


def test_two_step_login(client, tenant_a, monkeypatch):
    secret = client.post("/api/v1/auth/mfa/setup", headers=tenant_a).json()["secret"]
    import base64

    raw = base64.b32decode(secret)
    step = int(time.time()) // 30
    enable = lambda code: client.post("/api/v1/auth/mfa/enable", headers=tenant_a, json={"code": code})  # noqa: E731
    good = totp.code_at(raw, step)
    assert enable("000000" if good != "000000" else "111111").status_code == 400
    assert login(client, "alpha", "owner@alpha.com").status_code == 200  # not on yet
    assert enable(good).status_code == 200

    r = login(client, "alpha", "owner@alpha.com")
    assert r.status_code == 401 and r.json()["detail"] == "Two-step code required"
    wrong = login(client, "alpha", "owner@alpha.com", "bad-password")
    assert wrong.json()["detail"] == "Invalid credentials"  # says nothing about the code
    attempt = lambda code: client.post("/api/v1/auth/login", json={  # noqa: E731
        "tenant_slug": "alpha", "email": "owner@alpha.com", "password": PASSWORD, "code": code})
    assert attempt(good).status_code == 401  # each code works once
    fresh = attempt(totp.code_at(raw, step + 1))
    assert fresh.status_code == 200
    assert client.get("/api/v1/users/me", headers=bearer(fresh)).json()["mfa_enabled"] is True


def test_totp_matches_the_standard():
    assert totp.code_at(b"12345678901234567890", 59 // 30) == "287082"  # RFC 6238


def test_exact_words_settle_similar_products(client, tenant_a, monkeypatch):
    from app.services.vector_store import SearchHit

    near = SearchHit(0.71, 1, "a", None, 0, "Model X200 costs 900")
    exact = SearchHit(0.68, 2, "b", None, 0, "Model X500 costs 1500")
    monkeypatch.setattr(vector_store, "search", lambda *a, **k: [near, exact])
    assert rag.retrieve(1, "price of X500")[0] is exact


def test_arabic_words_are_compared_in_one_form():
    assert rag.terms("الأسعار والشحن للقاهرة") == rag.terms("اسعار شحن قاهرة")


def test_daily_numbers_and_setup_steps(client, tenant_a):
    setup = client.get("/api/v1/insights/overview", headers=tenant_a).json()["setup"]
    assert not any(setup.values())
    upload(client, tenant_a, process=True)
    ask(client, tenant_a, "How many days for a refund?")
    ask(client, tenant_a, "Mars rocket?")
    days = client.get("/api/v1/insights/daily", headers=tenant_a).json()
    assert len(days) == 14 and (days[-1]["answered"], days[-1]["unanswered"]) == (1, 1)
    setup = client.get("/api/v1/insights/overview", headers=tenant_a).json()["setup"]
    assert setup["knowledge"] and setup["tried"] and not setup["widget"]


def test_reserved_ids_cannot_be_written_through_the_api(client, tenant_a):
    from tests.test_integration import make_key

    r = client.put("/api/v1/integration/documents/text", headers=make_key(client, tenant_a, "documents:write"),
                   json={"external_id": "qa:1", "title": "x", "text": "long enough text here for it"})
    assert r.status_code == 422


def test_phone_numbers_keep_their_order_in_arabic_text():
    from app.services.prompts import no_answer_message

    assert "\u20660100 123 4567\u2069" in no_answer_message("سؤال؟", "واتساب: 0100 123 4567")
    assert no_answer_message("x?", "a@b.com").endswith("a@b.com")
