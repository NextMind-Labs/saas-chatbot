"""Tenant lifecycle, shared by the registration route and scripts/manage.py."""
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import Tenant, User


def create_tenant(
    db: Session, company: str, slug: str, owner_name: str, email: str, password: str
) -> tuple[Tenant, User]:
    """The caller commits. Raises IntegrityError when the slug is taken."""
    tenant = Tenant(name=company, slug=slug)
    db.add(tenant)
    db.flush()
    owner = User(
        tenant_id=tenant.id,
        name=owner_name,
        email=email.lower(),
        hashed_password=hash_password(password),
        role="owner",
    )
    db.add(owner)
    db.flush()
    return tenant, owner
