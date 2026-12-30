"""One chat flow shared by the dashboard, the server API and the website widget."""
import hashlib
import json
import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass

import anyio
from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal, as_utc, upsert, utcnow
from app.models import AnswerCache, Conversation, Message, Tenant
from app.services import ollama, prompts, rag, usage, webhooks
from app.services.ollama import AIBusyError, AIServiceError
from app.services.vector_store import VectorStoreError

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Actor:
    """Who is asking. A conversation can only be continued by the actor that started it."""

    tenant_id: int
    channel: str                         # dashboard | api | widget
    user_id: int | None = None
    external_user_id: str | None = None

    def owns(self):
        return (
            Conversation.tenant_id == self.tenant_id,
            Conversation.channel == self.channel,
            Conversation.user_id == self.user_id
            if self.user_id is not None
            else Conversation.user_id.is_(None),
            Conversation.external_user_id == self.external_user_id
            if self.external_user_id is not None
            else Conversation.external_user_id.is_(None),
        )


@dataclass
class Turn:
    """Everything needed to answer, copied out of the database so that no connection is
    held during a generation that can last a minute."""

    actor: Actor
    question: str
    conversation_id: int | None
    history: list[dict]
    period: str
    tenant_name: str
    instructions: str
    welcome_message: str
    support_contact: str
    kb_version: int
    top_k: int | None
    document_ids: list[int] | None


def find_conversation(db: Session, actor: Actor, conversation_id: int) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(Conversation.id == conversation_id, *actor.owns())
    )
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


def _load_history(db: Session, conversation_id: int) -> list[dict]:
    if settings.CHAT_HISTORY_MESSAGES <= 0:
        return []
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(settings.CHAT_HISTORY_MESSAGES)
    ).all()
    return [{"role": m.role, "content": m.content} for m in reversed(rows)]


def prepare(
    db: Session,
    actor: Actor,
    question: str,
    conversation_id: int | None = None,
    top_k: int | None = None,
    document_ids: list[int] | None = None,
) -> Turn:
    """Everything that can be refused is refused here, before any streaming starts."""
    history: list[dict] = []
    if conversation_id is not None:
        find_conversation(db, actor, conversation_id)
        history = _load_history(db, conversation_id)
    tenant = db.get(Tenant, actor.tenant_id)
    period = usage.reserve_message(db, tenant)
    turn = Turn(
        actor=actor,
        question=question,
        conversation_id=conversation_id,
        history=history,
        period=period,
        tenant_name=tenant.assistant_name or tenant.name,
        instructions=tenant.instructions,
        welcome_message=tenant.welcome_message,
        support_contact=tenant.support_contact,
        kb_version=tenant.kb_version,
        top_k=top_k,
        document_ids=document_ids,
    )
    db.rollback()  # hand the connection back to the pool
    return turn


def _cache_key(turn: Turn) -> str | None:
    """Only standalone questions are cached: a follow-up depends on its conversation."""
    if settings.ANSWER_CACHE_DAYS <= 0 or turn.history or turn.document_ids:
        return None
    parts = [
        turn.actor.tenant_id, turn.kb_version, settings.LLM_MODEL, turn.tenant_name,
        turn.instructions, turn.top_k, " ".join(turn.question.lower().split()),
    ]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def _read_cache(key: str | None) -> AnswerCache | None:
    if key is None:
        return None
    with SessionLocal() as db:
        row = db.get(AnswerCache, key)
        if row and (utcnow() - as_utc(row.created_at)).days < settings.ANSWER_CACHE_DAYS:
            db.expunge(row)
            return row
    return None


def _save(
    turn: Turn,
    answer: str,
    sources: list[dict],
    grounded: bool | None,
    model: str | None,
    latency_ms: int,
    stats: dict,
    cache_key: str | None = None,
) -> tuple[int | None, int | None]:
    actor = turn.actor
    with SessionLocal() as db:
        if turn.conversation_id is None:
            conversation = Conversation(
                tenant_id=actor.tenant_id,
                user_id=actor.user_id,
                channel=actor.channel,
                external_user_id=actor.external_user_id,
                title=turn.question[:60],
            )
            db.add(conversation)
            db.flush()
        else:
            conversation = db.get(Conversation, turn.conversation_id)
            if conversation is None:  # deleted while the answer was being written
                return None, None
            conversation.updated_at = utcnow()

        db.add(
            Message(
                conversation_id=conversation.id,
                tenant_id=actor.tenant_id,
                role="user",
                content=turn.question,
            )
        )
        db.flush()
        reply = Message(
            conversation_id=conversation.id,
            tenant_id=actor.tenant_id,
            role="assistant",
            content=answer,
            sources=sources,
            grounded=grounded,
            model=model,
            latency_ms=latency_ms,
        )
        db.add(reply)
        db.flush()
        usage.add_tokens(
            db, actor.tenant_id, turn.period,
            stats.get("prompt_eval_count") or 0, stats.get("eval_count") or 0,
        )
        if grounded is False:
            webhooks.emit(
                db, actor.tenant_id, "question.unanswered",
                {
                    "question": turn.question,
                    "conversation_id": conversation.id,
                    "channel": actor.channel,
                    "user_id": actor.external_user_id,
                },
            )
        if cache_key:
            db.execute(
                upsert(AnswerCache)
                .values(
                    key=cache_key, tenant_id=actor.tenant_id, answer=answer,
                    sources=sources, model=model, created_at=utcnow(),
                )
                .on_conflict_do_nothing()
            )
        db.commit()
        return conversation.id, reply.id


def _number_sources(used) -> list[dict]:
    return [
        {
            "index": i,
            "document_id": hit.document_id,
            "filename": hit.filename,
            "page": hit.page,
            "score": round(hit.score, 4),
            "snippet": hit.text.strip()[:300],
            "cited": False,
        }
        for i, hit in enumerate(used, start=1)
    ]


def run(turn: Turn) -> Iterator[tuple[str, dict]]:
    """Yields ("status"|"token", data) and finally ("done", full response)."""
    started = time.perf_counter()
    stats: dict = {}
    pieces: list[str] = []
    sources: list[dict] = []
    finished = False

    def done(answer, grounded, model, cached=False, cache_key=None):
        nonlocal finished
        latency = round((time.perf_counter() - started) * 1000)
        conversation_id, message_id = _save(
            turn, answer, sources, grounded, model, latency, stats, cache_key
        )
        finished = True
        return "done", {
            "conversation_id": conversation_id,
            "message_id": message_id,
            "answer": answer,
            "sources": sources,
            # small talk is neither grounded nor a failure to answer
            "grounded": bool(grounded),
            "no_answer": grounded is False,
            "model": model,
            "cached": cached,
            "latency_ms": latency,
        }

    try:
        reply = prompts.small_talk_reply(turn.question, turn.welcome_message)
        if reply:
            yield "token", {"text": reply}
            yield done(reply, None, None)
            return

        key = _cache_key(turn)
        hit = _read_cache(key)
        if hit:
            sources = hit.sources
            yield "token", {"text": hit.answer}
            yield done(hit.answer, True, hit.model, cached=True)
            return

        yield "status", {"stage": "searching"}
        previous = next((m["content"] for m in reversed(turn.history) if m["role"] == "user"), None)
        hits = rag.retrieve(
            turn.actor.tenant_id, turn.question, previous, turn.top_k, turn.document_ids
        )
        if not hits:
            reply = prompts.no_answer_message(turn.question, turn.support_contact)
            yield "token", {"text": reply}
            yield done(reply, False, None)
            return

        context, used = prompts.build_context(hits, settings.CONTEXT_MAX_CHARS)
        sources = _number_sources(used)
        messages = prompts.build_messages(
            turn.tenant_name, turn.question, context, turn.history,
            settings.CHAT_HISTORY_CHARS, turn.instructions,
        )
        yield "status", {"stage": "waiting"}
        with ollama.gate.slot(settings.LLM_QUEUE_TIMEOUT_SECONDS):
            yield "status", {"stage": "writing" if ollama.is_loaded() else "loading"}
            for text in ollama.chat_stream(messages, stats=stats):
                pieces.append(text)
                yield "token", {"text": text}

        answer = "".join(pieces).strip()
        cited = prompts.extract_citations(answer)
        for source in sources:
            source["cited"] = source["index"] in cited
        complete = stats.get("done_reason") != "length"
        yield done(answer, True, settings.LLM_MODEL, cache_key=key if complete else None)
    finally:
        if not finished:  # an error, or the visitor closed the page
            if pieces:
                partial = "".join(pieces).strip() + " …"
                _save(turn, partial, sources, True, settings.LLM_MODEL,
                      round((time.perf_counter() - started) * 1000), stats)
            else:
                with SessionLocal() as db:
                    usage.refund_message(db, turn.actor.tenant_id, turn.period)


_UNAVAILABLE = "The assistant is temporarily unavailable, please try again"
_BUSY = "The assistant is busy, please try again in a minute"


def answer(turn: Turn) -> dict:
    """The whole answer at once (non-streaming callers)."""
    try:
        for event, data in run(turn):
            if event == "done":
                return data
    except AIBusyError:
        raise HTTPException(status_code=503, detail=_BUSY, headers={"Retry-After": "30"})
    except (AIServiceError, VectorStoreError) as exc:
        # The reason holds internal addresses; it goes to the log, not to the caller.
        log.error("Chat failed: %s", exc)
        raise HTTPException(status_code=503, detail=_UNAVAILABLE)
    raise HTTPException(status_code=503, detail=_UNAVAILABLE)


class _ClosingStream(StreamingResponse):
    """Closes its generator the moment the visitor leaves. Left to garbage collection, an
    abandoned answer could keep the only generation slot for minutes and block everyone."""

    def __init__(self, generator, **kwargs):
        self._generator = generator
        super().__init__(generator, **kwargs)

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                await run_in_threadpool(self._generator.close)


def sse(turn: Turn, shape=lambda data: data) -> StreamingResponse:
    """Server-Sent Events. `shape` lets a route trim what its audience may see."""

    # On your own computer the screen shows the real reason. In production it may hold
    # internal addresses, so it stays in the log.
    def reason(exc: Exception) -> dict:
        return {} if settings.is_production or turn.actor.channel != "dashboard" else {
            "reason": str(exc)
        }

    def encode(event: str, data: dict) -> str:
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    def body():
        events = run(turn)
        try:
            for event, data in events:
                yield encode(event, shape(data) if event == "done" else data)
        except AIBusyError:
            yield encode("error", {"code": "busy", "detail": _BUSY})
        except (AIServiceError, VectorStoreError) as exc:
            log.error("Chat failed: %s", exc)
            yield encode("error", {"code": "unavailable", "detail": _UNAVAILABLE, **reason(exc)})
        except Exception:
            log.exception("Chat crashed")
            yield encode("error", {"code": "unavailable", "detail": _UNAVAILABLE})
        finally:
            events.close()  # releases the generation slot and stops Ollama

    return _ClosingStream(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
