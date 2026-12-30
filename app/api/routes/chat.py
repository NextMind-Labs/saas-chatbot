from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.rate_limit import enforce
from app.db.session import get_db
from app.models import Conversation, Message, User
from app.schemas.chat import ChatRequest, ChatResponse, ConversationResponse, MessageResponse
from app.schemas.integration import FeedbackRequest
from app.services import chat as chat_service
from app.services.chat import Actor, find_conversation

router = APIRouter(prefix="/chat", tags=["Chat"])


def _actor(user: User) -> Actor:
    return Actor(tenant_id=user.tenant_id, channel="dashboard", user_id=user.id)


def _prepare(data: ChatRequest, user: User, db: Session):
    enforce("chat_user", str(user.id), 20, 60)
    return chat_service.prepare(
        db, _actor(user), data.question, data.conversation_id, data.top_k, data.document_ids
    )


@router.post("", response_model=ChatResponse)
def chat(data: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return chat_service.answer(_prepare(data, user, db))


@router.post("/stream")
def chat_stream(
    data: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Server-Sent Events: status, token (repeated), then done or error."""
    return chat_service.sse(_prepare(data, user, db))


@router.get("/conversations", response_model=list[ConversationResponse])
def list_conversations(
    limit: int = Query(50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Conversation)
        .where(*_actor(user).owns())
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    ).all()


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageResponse])
def get_messages(
    conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    conversation = find_conversation(db, _actor(user), conversation_id)
    return db.scalars(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)
    ).all()


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    db.delete(find_conversation(db, _actor(user), conversation_id))
    db.commit()
    return {"message": "Conversation deleted successfully"}


@router.post("/messages/{message_id}/feedback")
def message_feedback(
    message_id: int,
    data: FeedbackRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    message = db.scalar(
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Message.id == message_id, Message.role == "assistant", *_actor(user).owns())
    )
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    message.feedback = data.value
    db.commit()
    return {"message": "Thank you"}
