from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_admin
from app.db.session import get_db
from app.models import User
from app.schemas.tenant import TenantResponse, TenantUpdate
from app.services.usage import audit

router = APIRouter(prefix="/tenants", tags=["Tenants"])


@router.get("/me", response_model=TenantResponse)
def get_my_tenant(user: User = Depends(get_current_user)):
    return user.tenant


@router.patch("/me", response_model=TenantResponse)
def update_my_tenant(
    data: TenantUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)
):
    changes = data.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(user.tenant, field, value.strip())
    audit(db, user.tenant_id, "settings.updated", ", ".join(changes), user.id)
    db.commit()
    return user.tenant
