import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.core.rate_limit import enforce
from app.core.security import webhook_secret
from app.db.session import get_db
from app.models import User, WebhookEndpoint
from app.schemas.integration import WebhookCreate, WebhookCreatedResponse, WebhookResponse
from app.services import webhooks
from app.services.usage import audit

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


def _own(db: Session, admin: User, webhook_id: int) -> WebhookEndpoint:
    endpoint = db.scalar(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == webhook_id, WebhookEndpoint.tenant_id == admin.tenant_id
        )
    )
    if not endpoint:
        raise HTTPException(status_code=404, detail="Webhook not found")
    return endpoint


@router.get("", response_model=list[WebhookResponse])
def list_webhooks(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db.scalars(
        select(WebhookEndpoint)
        .where(WebhookEndpoint.tenant_id == admin.tenant_id)
        .order_by(WebhookEndpoint.id)
    ).all()


@router.post("", response_model=WebhookCreatedResponse, status_code=201)
def create_webhook(
    data: WebhookCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    enforce("webhook_create", str(admin.tenant_id), 20, 3600)
    count = db.scalar(
        select(func.count(WebhookEndpoint.id)).where(WebhookEndpoint.tenant_id == admin.tenant_id)
    )
    if count >= 5:
        raise HTTPException(status_code=400, detail="At most 5 webhooks are allowed")
    try:
        webhooks.validate_url(data.url)
    except webhooks.WebhookError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    endpoint = WebhookEndpoint(
        tenant_id=admin.tenant_id,
        url=data.url,
        events=sorted(set(data.events)),
        secret_salt=secrets.token_hex(16),
    )
    db.add(endpoint)
    audit(db, admin.tenant_id, "webhook.created", data.url, admin.id)
    db.commit()
    return WebhookCreatedResponse(
        **WebhookResponse.model_validate(endpoint).model_dump(),
        secret=webhook_secret(endpoint.id, endpoint.secret_salt),
    )


@router.post("/{webhook_id}/test", status_code=202)
def test_webhook(
    webhook_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    enforce("webhook_test", str(admin.tenant_id), 20, 3600)
    webhooks.queue_delivery(db, _own(db, admin, webhook_id), "test", {"message": "It works"})
    db.commit()
    return {"message": "Test event queued"}


@router.delete("/{webhook_id}")
def delete_webhook(
    webhook_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    endpoint = _own(db, admin, webhook_id)
    audit(db, admin.tenant_id, "webhook.deleted", endpoint.url, admin.id)
    db.delete(endpoint)
    db.commit()
    return {"message": "Webhook deleted"}
