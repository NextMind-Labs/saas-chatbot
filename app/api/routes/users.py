from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_admin
from app.core.security import hash_password
from app.db.session import get_db
from app.models import User
from app.schemas.user import UserCreate, UserResponse, UserUpdate
from app.services.usage import audit

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)):
    return user


@router.get("", response_model=list[UserResponse])
def list_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db.scalars(
        select(User).where(User.tenant_id == admin.tenant_id).order_by(User.id)
    ).all()


@router.post("", response_model=UserResponse, status_code=201)
def create_user(
    data: UserCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    if data.role == "admin" and admin.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can create admins")
    user = User(
        tenant_id=admin.tenant_id,
        name=data.name,
        email=str(data.email).lower(),
        hashed_password=hash_password(data.password),
        role=data.role,
    )
    try:
        db.add(user)
        audit(db, admin.tenant_id, "user.created", f"{user.email} ({user.role})", admin.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="A user with this email already exists in this tenant"
        )
    return user


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    data: UserUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Change a role, suspend an account or reset its password."""
    user = db.scalar(select(User).where(User.id == user_id, User.tenant_id == admin.tenant_id))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role == "owner" or user.id == admin.id:
        raise HTTPException(status_code=403, detail="This account cannot be changed here")
    if admin.role != "owner" and (user.role == "admin" or data.role == "admin"):
        raise HTTPException(status_code=403, detail="Only the owner can manage admins")

    if data.role is not None:
        user.role = data.role
    if data.is_active is not None:
        user.is_active = data.is_active
    if data.new_password:
        user.hashed_password = hash_password(data.new_password)
    user.token_version += 1  # takes effect at once, not when the token expires
    changed = ", ".join(data.model_dump(exclude_none=True))  # field names only
    audit(db, admin.tenant_id, "user.updated", f"{user.email}: {changed}", admin.id)
    db.commit()
    return user
