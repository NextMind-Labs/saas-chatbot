from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Scope = Literal["chat", "documents:read", "documents:write"]


class APIKeyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    scopes: list[Scope] = Field(default=["chat"], min_length=1, max_length=3)
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class APIKeyResponse(BaseModel):
    id: int
    name: str
    prefix: str
    scopes: list[str]
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class APIKeyCreatedResponse(APIKeyResponse):
    api_key: str
