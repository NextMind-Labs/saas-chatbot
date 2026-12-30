from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.auth import PASSWORD


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = PASSWORD
    role: Literal["admin", "member"] = "member"


class UserUpdate(BaseModel):
    role: Literal["admin", "member"] | None = None
    is_active: bool | None = None
    new_password: str | None = Field(default=None, min_length=10, max_length=128)


class UserResponse(BaseModel):
    id: int
    tenant_id: int
    name: str
    email: EmailStr
    role: str
    is_active: bool
    mfa_enabled: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
