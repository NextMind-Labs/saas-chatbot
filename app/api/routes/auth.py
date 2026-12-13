
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Tenant, User
from app.schemas.auth import (
    RegisterRequest,
    LoginRequest,
    TokenResponse,
)
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
)
from app.core.config import settings


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post("/register", status_code=201)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
):
    email = str(data.email).lower()

    existing_tenant = db.scalar(
        select(Tenant).where(
            Tenant.slug == data.tenant_slug
        )
    )

    if existing_tenant:
        raise HTTPException(
            status_code=409,
            detail="Tenant slug already exists",
        )

    tenant = Tenant(
        name=data.company_name,
        slug=data.tenant_slug,
    )

    try:
        db.add(tenant)
        db.flush()

        user = User(
            tenant_id=tenant.id,
            name=data.owner_name,
            email=email,
            hashed_password=hash_password(data.password),
            role="owner",
        )

        db.add(user)
        db.commit()

        db.refresh(tenant)
        db.refresh(user)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Tenant or user already exists",
        )

    return {
        "message": "Tenant registered successfully",
        "tenant_id": tenant.id,
        "tenant_name": tenant.name,
        "owner_id": user.id,
        "owner_email": user.email,
    }


@router.post("/login", response_model=TokenResponse)
def login(
    data: LoginRequest,
    db: Session = Depends(get_db),
):
    email = str(data.email).lower()

    tenant = db.scalar(
        select(Tenant).where(
            Tenant.slug == data.tenant_slug,
            Tenant.is_active.is_(True),
        )
    )

    if not tenant:
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
        )

    user = db.scalar(
        select(User).where(
            User.tenant_id == tenant.id,
            User.email == email,
            User.is_active.is_(True),
        )
    )

    if not user or not verify_password(
        data.password,
        user.hashed_password,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
        )

    token = create_access_token(
        user_id=user.id,
        tenant_id=tenant.id,
        role=user.role,
    )

    return TokenResponse(
        access_token=token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
