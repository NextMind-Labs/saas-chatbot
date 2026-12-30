import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core import totp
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
from app.schemas.growth import MFACode, MFADisable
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

    if user.mfa_enabled:
        if not data.code:
            raise HTTPException(status_code=401, detail="Two-step code required")
        _use_code(db, user, data.code)
    audit(db, user.tenant_id, "login", None, user.id, ip)
    db.commit()
    return _token_for(user)


def _use_code(db: Session, user: User, code: str) -> None:
    step = totp.matching_step(totp.secret_for(user.id, user.mfa_salt), code, user.mfa_last_step)
    if step is None:
        raise HTTPException(status_code=401, detail="The two-step code is wrong")
    # Conditional, so two requests with the same code cannot both pass.
    used = db.execute(
        update(User)
        .where(User.id == user.id, User.mfa_last_step < step)
        .values(mfa_last_step=step)
    )
    if used.rowcount != 1:
        raise HTTPException(status_code=401, detail="The two-step code is wrong")


@router.post("/mfa/setup")
def mfa_setup(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """A new secret for the authenticator app. Nothing changes until it is confirmed."""
    if user.mfa_enabled:
        raise HTTPException(status_code=400, detail="Two-step login is already on")
    user.mfa_salt = secrets.token_hex(16)
    db.commit()
    secret = totp.secret_for(user.id, user.mfa_salt)
    return {"secret": totp.as_text(secret), "uri": totp.uri(secret, user.email)}


@router.post("/mfa/enable")
def mfa_enable(
    data: MFACode, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    enforce("mfa", str(user.id), 10, 900)
    if user.mfa_enabled or not user.mfa_salt:
        raise HTTPException(status_code=400, detail="Start the setup again")
    try:
        _use_code(db, user, data.code)
    except HTTPException as exc:  # 401 would sign the dashboard out
        raise HTTPException(status_code=400, detail=exc.detail)
    user.mfa_enabled = True
    audit(db, user.tenant_id, "mfa.enabled", None, user.id)
    db.commit()
    return {"message": "Two-step login is on"}


@router.post("/mfa/disable")
def mfa_disable(
    data: MFADisable, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    enforce("mfa", str(user.id), 10, 900)
    if not user.mfa_enabled:
        raise HTTPException(status_code=400, detail="Two-step login is off")
    if not verify_password(data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="The current password is wrong")
    try:
        _use_code(db, user, data.code)
    except HTTPException as exc:
        raise HTTPException(status_code=400, detail=exc.detail)
    user.mfa_enabled = False
    user.mfa_salt = None
    audit(db, user.tenant_id, "mfa.disabled", None, user.id)
    db.commit()
    return {"message": "Two-step login is off"}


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
