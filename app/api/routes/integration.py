
from fastapi import APIRouter, Depends

from app.api.dependencies import get_api_key_tenant
from app.models import Tenant


router = APIRouter(
    prefix="/integration",
    tags=["Integration"],
)


@router.get("/tenant")
def get_tenant_from_api_key(
    tenant: Tenant = Depends(get_api_key_tenant),
):
    return {
        "tenant_id": tenant.id,
        "tenant_name": tenant.name,
        "tenant_slug": tenant.slug,
    }
