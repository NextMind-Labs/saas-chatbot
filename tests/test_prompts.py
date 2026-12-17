from types import SimpleNamespace

from app.services.prompts import (
    build_context,
    build_messages,
    extract_citations,
    is_arabic,
    no_answer_message,
)


def hit(text, filename="a.pdf", page=None):
    return SimpleNamespace(text=text, filename=filename, page=page)


def test_context_is_numbered_with_sources():
    ctx, used = build_context([hit("alpha", "a.pdf", 3), hit("beta", "b.txt")], 5000)
    assert "[1] Source: a.pdf, page 3" in ctx
    assert "[2] Source: b.txt" in ctx and len(used) == 2


def test_context_respects_budget():
    hits = [hit("x" * 500) for _ in range(10)]
    ctx, used = build_context(hits, 1200)
    assert len(used) < 10 and len(ctx) <= 1300


def test_first_hit_is_truncated_not_dropped():
    ctx, used = build_context([hit("y" * 5000)], 1000)
    assert len(used) == 1 and len(ctx) <= 1000


def test_messages_layout_and_history():
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    msgs = build_messages("Acme", "What is the price?", "[1] Source: a\nprice 5", history)
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert "Acme" in msgs[0]["content"]
    assert "CONTEXT:" in msgs[-1]["content"] and "What is the price?" in msgs[-1]["content"]


def test_history_is_truncated():
    msgs = build_messages("A", "q", "c", [{"role": "assistant", "content": "z" * 5000}], 100)
    assert len(msgs[1]["content"]) == 100


def test_citations_extracted():
    assert extract_citations("See [1] and [3]. Also [2, 4].") == {1, 2, 3, 4}
    assert extract_citations("no citations here") == set()


def test_language_detection_for_fallback():
    assert is_arabic("ايه سياسة الاسترجاع؟")
    assert not is_arabic("What is the refund policy?")
    assert "مستندات" in no_answer_message("ايه الاسعار؟")
    assert "documents" in no_answer_message("prices?")
