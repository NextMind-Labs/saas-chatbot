"""Thin client for a local Ollama server (embeddings + chat)."""
import logging
import time

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)


class AIServiceError(Exception):
    """Ollama is unreachable, a model is missing, or it returned something unusable."""


def _request(method: str, path: str, timeout: float, json: dict | None = None) -> dict:
    url = settings.OLLAMA_BASE_URL.rstrip("/") + path
    try:
        response = httpx.request(method, url, json=json, timeout=timeout)
    except httpx.ConnectError as exc:
        raise AIServiceError(
            f"Cannot reach Ollama at {settings.OLLAMA_BASE_URL}. Is it running? (try: ollama serve)"
        ) from exc
    except httpx.TimeoutException as exc:
        raise AIServiceError(f"Ollama timed out after {timeout:.0f}s") from exc
    except httpx.HTTPError as exc:
        raise AIServiceError(f"Ollama request failed: {exc}") from exc

    if response.status_code != 200:
        detail = ""
        try:
            detail = response.json().get("error", "")
        except Exception:
            detail = response.text[:200]
        if response.status_code == 404 and json and json.get("model"):
            raise AIServiceError(
                f"Model '{json['model']}' is not installed. Run: ollama pull {json['model']}"
            )
        raise AIServiceError(f"Ollama error {response.status_code}: {detail}")

    try:
        return response.json()
    except ValueError as exc:
        raise AIServiceError("Ollama returned invalid JSON") from exc


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    vectors: list[list[float]] = []
    batch_size = max(1, settings.EMBEDDING_BATCH_SIZE)
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        data = _request(
            "POST",
            "/api/embed",
            settings.EMBEDDING_TIMEOUT_SECONDS,
            {"model": settings.EMBEDDING_MODEL, "input": batch},
        )
        embeddings = data.get("embeddings")
        if not embeddings or len(embeddings) != len(batch):
            raise AIServiceError("Ollama returned an unexpected number of embeddings")
        vectors.extend(embeddings)
    return vectors


def chat_completion(messages: list[dict], temperature: float | None = None) -> str:
    data = _request(
        "POST",
        "/api/chat",
        settings.LLM_TIMEOUT_SECONDS,
        {
            "model": settings.LLM_MODEL,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": settings.LLM_TEMPERATURE if temperature is None else temperature,
                "num_ctx": settings.LLM_NUM_CTX,
            },
        },
    )
    content = ((data.get("message") or {}).get("content") or "").strip()
    if not content:
        raise AIServiceError("The model returned an empty answer")
    return content


def _is_installed(name: str, installed: set[str]) -> bool:
    wanted = name if ":" in name else f"{name}:latest"
    return name in installed or wanted in installed


def health() -> dict:
    result = {
        "base_url": settings.OLLAMA_BASE_URL,
        "reachable": False,
        "llm_model": {"name": settings.LLM_MODEL, "installed": False},
        "embedding_model": {"name": settings.EMBEDDING_MODEL, "installed": False},
        "installed_models": [],
        "error": None,
    }
    try:
        data = _request("GET", "/api/tags", 5)
    except AIServiceError as exc:
        result["error"] = str(exc)
        return result

    installed = {m.get("name", "") for m in data.get("models", [])}
    result["reachable"] = True
    result["installed_models"] = sorted(installed)
    result["llm_model"]["installed"] = _is_installed(settings.LLM_MODEL, installed)
    result["embedding_model"]["installed"] = _is_installed(settings.EMBEDDING_MODEL, installed)
    return result


def selftest() -> dict:
    """Run one tiny embedding and one tiny generation; report latency."""
    t0 = time.perf_counter()
    vector = embed_texts(["hello world"])[0]
    embed_ms = round((time.perf_counter() - t0) * 1000)

    t1 = time.perf_counter()
    reply = chat_completion(
        [{"role": "user", "content": "Reply with exactly one word: OK"}], temperature=0
    )
    chat_ms = round((time.perf_counter() - t1) * 1000)

    return {
        "embedding": {
            "model": settings.EMBEDDING_MODEL,
            "dimensions": len(vector),
            "latency_ms": embed_ms,
        },
        "llm": {
            "model": settings.LLM_MODEL,
            "reply": reply[:100],
            "latency_ms": chat_ms,
        },
    }
