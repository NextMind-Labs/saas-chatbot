"""What the company's admins need to see: usage, all conversations, gaps, audit trail."""
from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, aliased

from app.api.dependencies import require_admin
from app.db.session import get_db, utcnow
from app.models import (
    AuditLog,
    Conversation,
    Document,
    Lead,
    Message,
    UsageCounter,
    User,
    Widget,
)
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
        select(func.count(Message.id)).where(
            *replies, Message.grounded.is_(False), Message.resolved.is_(False)
        )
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
        "new_leads": db.scalar(
            select(func.count(Lead.id)).where(Lead.tenant_id == tenant.id, Lead.is_done.is_(False))
        ),
        # The first steps of a new company, ticked off by what it has really done
        "setup": {
            "knowledge": statuses.get("indexed", 0) > 0,
            "tried": db.scalar(
                select(Message.id).where(Message.tenant_id == tenant.id).limit(1)
            ) is not None,
            "personality": bool(tenant.support_contact and tenant.welcome_message),
            "widget": db.scalar(
                select(Widget.id).where(Widget.tenant_id == tenant.id).limit(1)
            ) is not None,
            "live": db.scalar(
                select(Conversation.id)
                .where(Conversation.tenant_id == tenant.id, Conversation.channel == "widget")
                .limit(1)
            ) is not None,
        },
    }


@router.get("/daily")
def daily(
    days: int = Query(14, ge=7, le=90),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Answers per day (UTC), oldest first, with empty days included."""
    today = utcnow().date()
    first = today - timedelta(days=days - 1)
    day = func.date(Message.created_at)
    rows = db.execute(
        select(day, func.count(Message.id), func.sum(case((Message.grounded.is_(False), 1), else_=0)))
        .where(
            Message.tenant_id == admin.tenant_id,
            Message.role == "assistant",
            Message.created_at >= datetime.combine(first, time.min, tzinfo=timezone.utc),
        )
        .group_by(day)
    ).all()
    found = {str(d): (total, missed or 0) for d, total, missed in rows}
    return [
        {"day": str(d), "answered": found.get(str(d), (0, 0))[0] - found.get(str(d), (0, 0))[1],
         "unanswered": found.get(str(d), (0, 0))[1]}
        for d in (first + timedelta(days=i) for i in range(days))
    ]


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
        select(reply.id, question.content, reply.created_at, Conversation.channel)
        .select_from(reply)
        .join(question, question.id == asked)
        .join(Conversation, Conversation.id == reply.conversation_id)
        .where(
            reply.tenant_id == admin.tenant_id,
            reply.role == "assistant",
            reply.grounded.is_(False),
            reply.resolved.is_(False),
        )
        .order_by(reply.id.desc())
        .limit(limit)
    ).all()
    return [
        {"message_id": i, "question": q, "asked_at": at, "channel": channel}
        for i, q, at, channel in rows
    ]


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
