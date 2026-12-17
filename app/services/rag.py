"""Retrieval + answer generation. Knows nothing about HTTP or the database,
so Day 8 (API-key / widget chat) can reuse it as is."""
import logging
from dataclasses import dataclass

from app.core.config import settings
from app.services import ollama, vector_store
from app.services.prompts import (
    build_context,
    build_messages,
    extract_citations,
    no_answer_message,
)

log = logging.getLogger(__name__)


@dataclass
class RagResult:
    answer: str
    sources: list[dict]
    model: str | None
    grounded: bool   # False => nothing relevant was found, the LLM was not called


def retrieve(
    tenant_id: int,
    question: str,
    top_k: int | None = None,
    document_ids: list[int] | None = None,
):
    vector = ollama.embed_texts([question])[0]
    hits = vector_store.search(
        tenant_id=tenant_id,
        vector=vector,
        top_k=top_k or settings.RETRIEVAL_TOP_K,
        document_ids=document_ids,
    )
    return [h for h in hits if h.score >= settings.RETRIEVAL_MIN_SCORE]


def generate_answer(
    tenant_id: int,
    tenant_name: str,
    question: str,
    history: list[dict] | None = None,
    top_k: int | None = None,
    document_ids: list[int] | None = None,
) -> RagResult:
    hits = retrieve(tenant_id, question, top_k, document_ids)

    if not hits:
        return RagResult(
            answer=no_answer_message(question), sources=[], model=None, grounded=False
        )

    context, used = build_context(hits, settings.CONTEXT_MAX_CHARS)
    messages = build_messages(tenant_name, question, context, history)
    answer = ollama.chat_completion(messages)

    cited = extract_citations(answer)
    sources = [
        {
            "index": i,
            "document_id": hit.document_id,
            "filename": hit.filename,
            "page": hit.page,
            "score": round(hit.score, 4),
            "snippet": hit.text.strip()[:300],
            "cited": i in cited,
        }
        for i, hit in enumerate(used, start=1)
    ]
    return RagResult(answer=answer, sources=sources, model=settings.LLM_MODEL, grounded=True)
