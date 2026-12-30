"""Widget management (dashboard) and the public endpoints the website widget calls."""
import secrets
import uuid

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import bearer_scheme, require_admin
from app.core.rate_limit import client_ip, enforce
from app.core.security import create_widget_token, decode_widget_token
from app.db.session import get_db
from app.models import Conversation, Lead, Message, Tenant, User, Widget
from app.schemas.growth import LeadCreate
from app.schemas.integration import (
    WidgetChatRequest,
    WidgetFeedback,
    WidgetFields,
    WidgetResponse,
    WidgetSessionResponse,
)
from app.services import chat as chat_service
from app.services import webhooks
from app.services.chat import Actor
from app.services.usage import audit

router = APIRouter(prefix="/widgets", tags=["Widgets"])
public_router = APIRouter(prefix="/widget", tags=["Public widget"])


def _own_widget(db: Session, admin: User, widget_id: int) -> Widget:
    widget = db.scalar(
        select(Widget).where(Widget.id == widget_id, Widget.tenant_id == admin.tenant_id)
    )
    if not widget:
        raise HTTPException(status_code=404, detail="Widget not found")
    return widget


@router.get("", response_model=list[WidgetResponse])
def list_widgets(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db.scalars(
        select(Widget).where(Widget.tenant_id == admin.tenant_id).order_by(Widget.id)
    ).all()


@router.post("", response_model=WidgetResponse, status_code=201)
def create_widget(
    data: WidgetFields, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    widget = Widget(
        tenant_id=admin.tenant_id,
        public_key="pk_live_" + secrets.token_urlsafe(18),
        **data.model_dump(),
    )
    db.add(widget)
    audit(db, admin.tenant_id, "widget.created", data.name, admin.id)
    db.commit()
    return widget


@router.put("/{widget_id}", response_model=WidgetResponse)
def update_widget(
    widget_id: int,
    data: WidgetFields,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    widget = _own_widget(db, admin, widget_id)
    for field, value in data.model_dump().items():
        setattr(widget, field, value)
    audit(db, admin.tenant_id, "widget.updated", data.name, admin.id)
    db.commit()
    return widget


@router.delete("/{widget_id}")
def delete_widget(
    widget_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    widget = _own_widget(db, admin, widget_id)
    audit(db, admin.tenant_id, "widget.deleted", widget.name, admin.id)
    db.delete(widget)
    db.commit()
    return {"message": "Widget deleted"}


# ------------------------------------------------------------------ public side


def _active(db: Session, widget: Widget | None) -> Widget:
    tenant = db.get(Tenant, widget.tenant_id) if widget else None
    if not widget or not widget.is_active or not tenant.is_active:
        raise HTTPException(status_code=404, detail="Widget not found")
    return widget


def _check_origin(request: Request, widget: Widget) -> None:
    """Browsers always send Origin on POST. A script outside a browser can forge it, which
    is why the visitor token, the rate limits and the monthly limit exist as well."""
    origin = (request.headers.get("origin") or "").lower()
    own_page = origin.split("://", 1)[-1] == (request.headers.get("host") or "").lower()
    if not origin or not (own_page or origin in widget.allowed_origins):
        raise HTTPException(status_code=403, detail="This website is not allowed to use the widget")


@public_router.get("/{public_key}/config")
def widget_config(public_key: str, request: Request, db: Session = Depends(get_db)):
    enforce("widget_config", client_ip(request), 120, 60)
    widget = _active(db, db.scalar(select(Widget).where(Widget.public_key == public_key)))
    tenant = db.get(Tenant, widget.tenant_id)
    return {
        "title": widget.title,
        "color": widget.color,
        "welcome_message": tenant.welcome_message,
        "show_sources": widget.show_sources,
        "starters": widget.starters,
        "collect_leads": widget.collect_leads,
        "support_contact": tenant.support_contact,
    }


@public_router.post("/{public_key}/session", response_model=WidgetSessionResponse)
def widget_session(public_key: str, request: Request, db: Session = Depends(get_db)):
    enforce("widget_session", client_ip(request), 30, 3600)
    widget = _active(db, db.scalar(select(Widget).where(Widget.public_key == public_key)))
    _check_origin(request, widget)
    return WidgetSessionResponse(
        token=create_widget_token(widget.id, uuid.uuid4().hex), expires_in=12 * 3600
    )


def _visitor(request: Request, credentials, db: Session) -> tuple[Widget, Actor]:
    try:
        payload = decode_widget_token(credentials.credentials if credentials else "")
        session_id, widget_id = str(payload["sub"]), int(payload["wid"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    widget = _active(db, db.get(Widget, widget_id))
    _check_origin(request, widget)
    return widget, Actor(
        tenant_id=widget.tenant_id, channel="widget", external_user_id=session_id
    )


@public_router.post("/chat")
def widget_chat(
    data: WidgetChatRequest,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    """Always streams (SSE)."""
    widget, actor = _visitor(request, credentials, db)
    session_id = actor.external_user_id
    enforce("widget_visitor", session_id, 10, 60)
    enforce("widget_ip", client_ip(request), 100, 3600)

    show_sources = widget.show_sources
    turn = chat_service.prepare(db, actor, data.question, data.conversation_id)

    def for_visitors(result: dict) -> dict:
        """Visitors never see document text, scores, ids or the model name."""
        sources = [
            {"index": s["index"], "filename": s["filename"], "page": s["page"]}
            for s in result["sources"]
            if s["cited"]
        ]
        return {
            "conversation_id": result["conversation_id"],
            "message_id": result["message_id"],
            "answer": result["answer"],
            "grounded": result["grounded"],
            "no_answer": result["no_answer"],
            "sources": sources if show_sources else [],
        }

    return chat_service.sse(turn, for_visitors)


@public_router.post("/feedback")
def widget_feedback(
    data: WidgetFeedback,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    _, actor = _visitor(request, credentials, db)
    enforce("widget_feedback", actor.external_user_id, 30, 600)
    message = db.scalar(
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Message.id == data.message_id, Message.role == "assistant", *actor.owns())
    )
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    message.feedback = data.value
    db.commit()
    return {"message": "Thank you"}


@public_router.post("/lead", status_code=201)
def widget_lead(
    data: LeadCreate,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    """A visitor leaves a name and a number so that a person can get back to them."""
    widget, actor = _visitor(request, credentials, db)
    if not widget.collect_leads:
        raise HTTPException(status_code=403, detail="Contact requests are off")
    enforce("lead_visitor", actor.external_user_id, 3, 3600)
    enforce("lead_ip", client_ip(request), 10, 3600)
    if data.conversation_id is not None:
        chat_service.find_conversation(db, actor, data.conversation_id)
    lead = Lead(tenant_id=widget.tenant_id, **data.model_dump())
    db.add(lead)
    db.flush()
    webhooks.emit(db, widget.tenant_id, "lead.created", {
        "lead_id": lead.id, "name": lead.name, "contact": lead.contact, "note": lead.note,
    })
    db.commit()
    return {"message": "Received"}
