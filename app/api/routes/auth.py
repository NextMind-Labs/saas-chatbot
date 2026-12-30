from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.core.rate_limit import client_ip, enforce
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models import Tenant, User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)
from app.services.tenants import create_tenant
from app.services.usage import audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _token_for(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id, user.tenant_id, user.token_version),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/options")
def auth_options():
    return {
        "registration_open": settings.ALLOW_PUBLIC_REGISTRATION,
        "site_widget_key": settings.SITE_WIDGET_KEY or None,
    }


@router.post("/register", status_code=201)
def register(data: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    if not settings.ALLOW_PUBLIC_REGISTRATION:
        raise HTTPException(status_code=403, detail="Registration is closed")
    enforce("register", client_ip(request), 5, 3600)
    try:
        tenant, user = create_tenant(
            db, data.company_name, data.tenant_slug, data.owner_name, str(data.email), data.password
        )
        audit(db, tenant.id, "tenant.registered", tenant.slug, user.id, client_ip(request))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Tenant slug already exists")
    return {
        "message": "Tenant registered successfully",
        "tenant_id": tenant.id,
        "tenant_name": tenant.name,
        "owner_id": user.id,
        "owner_email": user.email,
    }


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    email = str(data.email).lower()
    enforce("login_ip", ip, 50, 900)
    enforce("login_account", f"{data.tenant_slug}|{email}", settings.LOGIN_MAX_ATTEMPTS, 900)

    user = db.scalar(
        select(User)
        .join(Tenant, Tenant.id == User.tenant_id)
        .where(
            Tenant.slug == data.tenant_slug,
            Tenant.is_active.is_(True),
            User.email == email,
            User.is_active.is_(True),
        )
    )
    # One answer and one duration, whichever part was wrong.
    if not verify_password(data.password, user.hashed_password if user else None):
        if user:
            audit(db, user.tenant_id, "login.failed", email, user.id, ip)
            db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials")

    audit(db, user.tenant_id, "login", None, user.id, ip)
    db.commit()
    return _token_for(user)


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    data: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Signs out every other session and returns a fresh token for this one."""
    enforce("change_password", str(user.id), 10, 900)
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="The current password is wrong")
    user.hashed_password = hash_password(data.new_password)
    user.token_version += 1
    audit(db, user.tenant_id, "password.changed", None, user.id, client_ip(request))
    db.commit()
    return _token_for(user)


@router.post("/logout-all")
def logout_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.token_version += 1
    db.commit()
    return {"message": "Signed out everywhere"}
