"""Thin client for a local Ollama server (embeddings + chat)."""
import json
import logging
import re
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)


class AIServiceError(Exception):
    """Ollama is unreachable, a model is missing, or it returned something unusable."""


class AIBusyError(AIServiceError):
    """Every generation slot is taken and the waiting line is full."""


class _Gate:
    """Bounds CPU load: N generations at once, M waiting, everyone else is told to retry.
    Without it a burst of visitors would make every answer time out."""

    def __init__(self, running: int, waiting: int):
        self._slots = threading.BoundedSemaphore(running)
        self._line = threading.BoundedSemaphore(running + waiting)

    @contextmanager
    def slot(self, timeout: float):
        if not self._line.acquire(blocking=False):
            raise AIBusyError("The assistant is busy")
        try:
            if not self._slots.acquire(timeout=timeout):
                raise AIBusyError("The assistant is busy")
            try:
                yield
            finally:
                self._slots.release()
        finally:
            self._line.release()


gate = _Gate(max(1, settings.LLM_MAX_CONCURRENT), max(0, settings.LLM_MAX_WAITING))


def _error_from(status: int, text: str, model: str | None) -> AIServiceError:
    if status == 404 and model:
        return AIServiceError(f"Model '{model}' is not installed. Run: ollama pull {model}")
    try:
        text = json.loads(text).get("error", "")
    except Exception:
        pass
    return AIServiceError(f"Ollama error {status}: {text[:200]}")


def _request(method: str, path: str, timeout: float, body: dict | None = None) -> dict:
    url = settings.OLLAMA_BASE_URL.rstrip("/") + path
    try:
        response = httpx.request(method, url, json=body, timeout=timeout)
    except httpx.ConnectError as exc:
        raise AIServiceError(
            f"Cannot reach Ollama at {settings.OLLAMA_BASE_URL}. Is it running? (try: ollama serve)"
        ) from exc
    except httpx.TimeoutException as exc:
        raise AIServiceError(f"Ollama timed out after {timeout:.0f}s") from exc
    except httpx.HTTPError as exc:
        raise AIServiceError(f"Ollama request failed: {exc}") from exc

    if response.status_code != 200:
        raise _error_from(response.status_code, response.text, (body or {}).get("model"))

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
            {
                "model": settings.EMBEDDING_MODEL,
                "input": batch,
                "keep_alive": settings.LLM_KEEP_ALIVE,
            },
        )
        embeddings = data.get("embeddings")
        if not embeddings or len(embeddings) != len(batch):
            raise AIServiceError("Ollama returned an unexpected number of embeddings")
        vectors.extend(embeddings)
    return vectors


def chat_stream(
    messages: list[dict], temperature: float | None = None, stats: dict | None = None
) -> Iterator[str]:
    """Yield the answer piece by piece. `stats` receives Ollama's token counts and timings.
    Closing the generator drops the connection, which makes Ollama stop generating."""
    options = {
        "temperature": settings.LLM_TEMPERATURE if temperature is None else temperature,
        "num_ctx": settings.LLM_NUM_CTX,
        "num_predict": settings.LLM_MAX_TOKENS,
    }
    if settings.LLM_NUM_THREAD > 0:
        options["num_thread"] = settings.LLM_NUM_THREAD
    body = {
        "model": settings.LLM_MODEL,
        "messages": messages,
        "stream": True,
        "think": settings.LLM_THINK,
        "keep_alive": settings.LLM_KEEP_ALIVE,
        "options": options,
    }
    timeout = settings.LLM_TIMEOUT_SECONDS
    deadline = time.monotonic() + timeout
    url = settings.OLLAMA_BASE_URL.rstrip("/") + "/api/chat"
    produced = False
    try:
        with httpx.stream("POST", url, json=body, timeout=timeout) as response:
            if response.status_code != 200:
                response.read()
                raise _error_from(response.status_code, response.text, settings.LLM_MODEL)
            for line in response.iter_lines():
                if not line:
                    continue
                part = json.loads(line)
                if part.get("error"):
                    raise AIServiceError(f"Ollama error: {part['error']}")
                text = (part.get("message") or {}).get("content") or ""
                if text:
                    produced = True
                    yield text
                if part.get("done"):
                    if stats is not None:
                        stats.update({k: v for k, v in part.items() if k != "message"})
                    break
                if time.monotonic() > deadline:
                    raise AIServiceError(f"Ollama timed out after {timeout}s")
    except httpx.ConnectError as exc:
        raise AIServiceError(
            f"Cannot reach Ollama at {settings.OLLAMA_BASE_URL}. Is it running?"
        ) from exc
    except httpx.TimeoutException as exc:
        raise AIServiceError(f"Ollama timed out after {timeout}s") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise AIServiceError(f"Ollama request failed: {exc}") from exc
    if not produced:
        raise AIServiceError("The model returned an empty answer")


def chat_completion(messages: list[dict], temperature: float | None = None) -> str:
    answer = "".join(chat_stream(messages, temperature))
    # Some models print their reasoning inline even when asked not to.
    return re.sub(r"<think>.*?</think>", "", answer, flags=re.S).strip()


def is_loaded() -> bool:
    """Is the chat model in RAM already? When unsure, say yes: it only drives a message."""
    try:
        running = httpx.get(settings.OLLAMA_BASE_URL.rstrip("/") + "/api/ps", timeout=2).json()
        names = {m.get("name", "") for m in running.get("models") or []}
        return _is_installed(settings.LLM_MODEL, names)
    except (httpx.HTTPError, ValueError, AttributeError):
        return True


def warm_up() -> None:
    """Load both models ahead of the first question, which would otherwise wait for the disk
    (tens of seconds). Same options as real chats, or Ollama would load the model again."""
    try:
        started = time.perf_counter()
        embed_texts(["hi"])
        with gate.slot(settings.LLM_QUEUE_TIMEOUT_SECONDS):
            for _ in chat_stream([{"role": "user", "content": "hi"}]):
                break
        log.info("Models are loaded (%.0fs)", time.perf_counter() - started)
    except AIServiceError as exc:
        log.error("The assistant cannot answer yet: %s", exc)


def _is_installed(name: str, installed: set[str]) -> bool:
    wanted = name if ":" in name else f"{name}:latest"
    return name in installed or wanted in installed


def health() -> dict:
    result = {
        "base_url": settings.OLLAMA_BASE_URL,
        "reachable": False,
        "ready": False,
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
    result["ready"] = (
        result["llm_model"]["installed"] and result["embedding_model"]["installed"]
    )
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
