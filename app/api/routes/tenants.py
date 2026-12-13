
from fastapi import APIRouter, Depends

from app.api.dependencies import get_current_user
from app.models import User
from app.schemas.tenant import TenantResponse


router = APIRouter(
    prefix="/tenants",
    tags=["Tenants"],
)


@router.get("/me", response_model=TenantResponse)
def get_my_tenant(
    current_user: User = Depends(get_current_user),
):
    return current_user.tenant
