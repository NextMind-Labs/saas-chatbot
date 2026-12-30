"""What the company's admins need to see: usage, all conversations, gaps, audit trail."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.api.dependencies import require_admin
from app.db.session import get_db, utcnow
from app.models import AuditLog, Conversation, Document, Message, UsageCounter, User
from app.schemas.chat import ConversationResponse, MessageResponse
from app.services.usage import current_period, storage_totals

router = APIRouter(prefix="/insights", tags=["Insights"])


@router.get("/overview")
def overview(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    tenant = admin.tenant
    count, size = storage_totals(db, tenant.id)
    counter = db.get(UsageCounter, (tenant.id, current_period()))
    since = utcnow() - timedelta(days=30)
    replies = (
        Message.tenant_id == tenant.id,
        Message.role == "assistant",
        Message.created_at >= since,
    )
    unanswered = db.scalar(
        select(func.count(Message.id)).where(*replies, Message.grounded.is_(False))
    )
    # Generated answers only: cached and instant replies would flatter the number.
    average = db.scalar(
        select(func.avg(Message.latency_ms)).where(
            *replies, Message.model.is_not(None), Message.latency_ms > 500
        )
    )
    feedback = dict(
        db.execute(
            select(Message.feedback, func.count(Message.id))
            .where(*replies, Message.feedback.is_not(None))
            .group_by(Message.feedback)
        ).all()
    )
    statuses = dict(
        db.execute(
            select(Document.status, func.count(Document.id))
            .where(Document.tenant_id == tenant.id)
            .group_by(Document.status)
        ).all()
    )
    return {
        "messages_this_month": counter.messages if counter else 0,
        "monthly_messages": tenant.monthly_messages,
        "documents": count,
        "max_documents": tenant.max_documents,
        "storage_bytes": size,
        "max_storage_mb": tenant.max_storage_mb,
        "document_statuses": statuses,
        "unanswered_30d": unanswered,
        "average_answer_ms": round(average) if average else None,
        "feedback_up": feedback.get(1, 0),
        "feedback_down": feedback.get(-1, 0),
    }


@router.get("/conversations", response_model=list[ConversationResponse])
def all_conversations(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Customer conversations (website and API). Colleagues' own dashboard chats stay private."""
    return db.scalars(
        select(Conversation)
        .where(Conversation.tenant_id == admin.tenant_id, Conversation.channel != "dashboard")
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageResponse])
def conversation_messages(
    conversation_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    found = db.scalar(
        select(Conversation.id).where(
            Conversation.id == conversation_id,
            Conversation.tenant_id == admin.tenant_id,
            Conversation.channel != "dashboard",
        )
    )
    if not found:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return db.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id)
    ).all()


@router.get("/unanswered")
def unanswered_questions(
    limit: int = Query(50, ge=1, le=200),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Questions the documents could not answer: the list of what to upload next."""
    reply, question = aliased(Message), aliased(Message)
    asked = (
        select(func.max(question.id))
        .where(
            question.conversation_id == reply.conversation_id,
            question.role == "user",
            question.id < reply.id,
        )
        .correlate(reply)
        .scalar_subquery()
    )
    rows = db.execute(
        select(question.content, reply.created_at, Conversation.channel)
        .select_from(reply)
        .join(question, question.id == asked)
        .join(Conversation, Conversation.id == reply.conversation_id)
        .where(
            reply.tenant_id == admin.tenant_id,
            reply.role == "assistant",
            reply.grounded.is_(False),
        )
        .order_by(reply.id.desc())
        .limit(limit)
    ).all()
    return [{"question": q, "asked_at": at, "channel": channel} for q, at, channel in rows]


@router.get("/audit-logs")
def audit_logs(
    limit: int = Query(100, ge=1, le=500),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.tenant_id == admin.tenant_id)
        .order_by(AuditLog.id.desc())
        .limit(limit)
    ).all()
    return [
        {"action": a.action, "target": a.target, "user": email, "ip": a.ip, "at": a.created_at}
        for a, email in rows
    ]
