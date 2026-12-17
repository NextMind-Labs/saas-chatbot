import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models import Conversation, Message, User
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    MessageResponse,
)
from app.services import rag
from app.services.ollama import AIServiceError
from app.services.vector_store import VectorStoreError

log = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["Chat"])


def _get_own_conversation(db: Session, user: User, conversation_id: int) -> Conversation:
    """Conversations are private to (tenant, user)."""
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.tenant_id == user.tenant_id,
            Conversation.user_id == user.id,
        )
    )
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


def _load_history(db: Session, conversation_id: int) -> list[dict]:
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


@router.post("", response_model=ChatResponse)
def chat(
    data: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = None
    history: list[dict] = []
    if data.conversation_id is not None:
        conversation = _get_own_conversation(db, current_user, data.conversation_id)
        history = _load_history(db, conversation.id)

    try:
        result = rag.generate_answer(
            tenant_id=current_user.tenant_id,
            tenant_name=current_user.tenant.name,
            question=data.question,
            history=history,
            top_k=data.top_k,
            document_ids=data.document_ids,
        )
    except (AIServiceError, VectorStoreError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    if conversation is None:
        conversation = Conversation(
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            title=data.question[:60],
        )
        db.add(conversation)
        db.flush()

    db.add(
        Message(
            conversation_id=conversation.id,
            tenant_id=current_user.tenant_id,
            role="user",
            content=data.question,
        )
    )
    assistant = Message(
        conversation_id=conversation.id,
        tenant_id=current_user.tenant_id,
        role="assistant",
        content=result.answer,
        sources=result.sources,
        model=result.model,
    )
    db.add(assistant)
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assistant)

    return ChatResponse(
        conversation_id=conversation.id,
        message_id=assistant.id,
        answer=result.answer,
        sources=result.sources,
        grounded=result.grounded,
        model=result.model,
    )


@router.get("/conversations", response_model=list[ConversationResponse])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Conversation)
        .where(
            Conversation.tenant_id == current_user.tenant_id,
            Conversation.user_id == current_user.id,
        )
        .order_by(Conversation.updated_at.desc())
    ).all()


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessageResponse],
)
def get_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = _get_own_conversation(db, current_user, conversation_id)
    return db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.id)
    ).all()


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = _get_own_conversation(db, current_user, conversation_id)
    db.delete(conversation)
    db.commit()
    return {"message": "Conversation deleted successfully"}
