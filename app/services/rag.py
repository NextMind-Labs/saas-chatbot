"""Retrieval. Knows nothing about HTTP, users or the relational database."""
from app.core.config import settings
from app.services import ollama, vector_store


def retrieve(
    tenant_id: int,
    question: str,
    previous_question: str | None = None,
    top_k: int | None = None,
    document_ids: list[int] | None = None,
):
    """Best matching chunks. Follow-ups like "and how much is it?" mean nothing alone, so
    they are also searched together with the question before them."""
    queries = [question]
    if previous_question:
        queries.append(f"{previous_question}\n{question}")
    limit = top_k or settings.RETRIEVAL_TOP_K

    best = {}
    for vector in ollama.embed_texts(queries):
        for hit in vector_store.search(tenant_id, vector, limit, document_ids):
            key = (hit.document_id, hit.chunk_index)
            if hit.score >= settings.RETRIEVAL_MIN_SCORE and (
                key not in best or hit.score > best[key].score
            ):
                best[key] = hit
    return sorted(best.values(), key=lambda h: h.score, reverse=True)[:limit]
