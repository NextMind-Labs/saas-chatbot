
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import User
from app.api.dependencies import require_admin
from app.core.security import hash_password
from app.schemas.user import UserCreate, UserResponse


router = APIRouter(
    prefix="/users",
    tags=["Users"],
)


@router.get("", response_model=list[UserResponse])
def list_users(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(User).where(
            User.tenant_id == current_user.tenant_id
        ).order_by(User.id)
    ).all()


@router.post("", response_model=UserResponse, status_code=201)
def create_user(
    data: UserCreate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if data.role not in ("admin", "member"):
        raise HTTPException(
            status_code=400,
            detail="Allowed roles: admin, member",
        )

    if data.role == "admin" and current_user.role != "owner":
        raise HTTPException(
            status_code=403,
            detail="Only the owner can create admins",
        )

    user = User(
        tenant_id=current_user.tenant_id,
        name=data.name,
        email=str(data.email).lower(),
        hashed_password=hash_password(data.password),
        role=data.role,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A user with this email already exists in this tenant",
        )

    return user
