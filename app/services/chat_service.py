"""Conversation persistence around the RAG core. Shared by the authenticated chat
(/chat) and the public API-key chat (/integration/chat)."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Conversation, Message, Tenant
from app.services import rag


def load_history(db: Session, conversation_id: int) -> list[dict]:
    limit = settings.CHAT_HISTORY_MESSAGES
    if limit <= 0:
        return []
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(limit)
    ).all()
    return [{"role": m.role, "content": m.content} for m in reversed(rows)]


def run_chat(
    db: Session,
    *,
    tenant: Tenant,
    question: str,
    conversation: Conversation | None = None,
    user_id: int | None = None,
    external_id: str | None = None,
    top_k: int | None = None,
    document_ids: list[int] | None = None,
):
    """Answer a question and store both messages.
    Raises AIServiceError / VectorStoreError (nothing is stored in that case)."""
    history = load_history(db, conversation.id) if conversation is not None else []

    result = rag.generate_answer(
        tenant_id=tenant.id,
        tenant_name=tenant.name,
        question=question,
        history=history,
        top_k=top_k,
        document_ids=document_ids,
    )

    if conversation is None:
        conversation = Conversation(
            tenant_id=tenant.id,
            user_id=user_id,
            external_id=external_id,
            title=question[:60],
        )
        db.add(conversation)
        db.flush()

    db.add(
        Message(
            conversation_id=conversation.id,
            tenant_id=tenant.id,
            role="user",
            content=question,
        )
    )
    assistant = Message(
        conversation_id=conversation.id,
        tenant_id=tenant.id,
        role="assistant",
        content=result.answer,
        sources=result.sources,
        model=result.model,
    )
    db.add(assistant)
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assistant)
    return conversation, assistant, result
