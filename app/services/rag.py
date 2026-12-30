"""Retrieval. Knows nothing about HTTP, users or the relational database."""
import re

from app.core.config import settings
from app.services import ollama, vector_store

_STOP = set(
    "the a an is are of to in for and or on at do does you your i my me we what how when where which can "
    "في من على الى عن هل ما ماذا كيف متى اين هو هي ده دي ايه ازاي فين امتى عندكم عندك ممكن عايز اقدر انا او ثم مع".split()
)


def terms(text: str) -> set[str]:
    """Words that matter, written one way: no diacritics, hamza forms or 'ال'."""
    text = re.sub(r"[\u064B-\u0652\u0640]", "", text.lower())
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    words = set()
    for word in re.findall(r"\w+", text):
        word = re.sub(r"^(وال|بال|فال|كال|لل|ال)(?=\w{3})", "", word)
        if len(word) > 1 and word not in _STOP:
            words.add(word)
    return words


def retrieve(
    tenant_id: int,
    question: str,
    previous_question: str | None = None,
    top_k: int | None = None,
    document_ids: list[int] | None = None,
):
    """Hybrid search: candidates by meaning, then ordered by meaning plus shared words.
    Meaning alone confuses similar products; exact names and codes settle it.

    Follow-ups like "and how much is it?" mean nothing alone, so they are also searched
    together with the question before them."""
    queries = [question]
    if previous_question:
        queries.append(f"{previous_question}\n{question}")
    limit = top_k or settings.RETRIEVAL_TOP_K
    asked = terms(" ".join(queries))

    best = {}
    for vector in ollama.embed_texts(queries):
        for hit in vector_store.search(tenant_id, vector, limit * 4, document_ids):
            key = (hit.document_id, hit.chunk_index)
            if hit.score >= settings.RETRIEVAL_MIN_SCORE and (
                key not in best or hit.score > best[key].score
            ):
                best[key] = hit

    def rank(hit) -> float:
        shared = len(asked & terms(hit.text)) / len(asked) if asked else 0
        return hit.score + settings.RETRIEVAL_KEYWORD_WEIGHT * shared

    return sorted(best.values(), key=rank, reverse=True)[:limit]
