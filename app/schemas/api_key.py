
from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict


class APIKeyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class APIKeyCreatedResponse(BaseModel):
    id: int
    name: str
    prefix: str
    api_key: str
    created_at: datetime


class APIKeyResponse(BaseModel):
    id: int
    name: str
    prefix: str
    created_at: datetime
    revoked_at: datetime | None

    model_config = ConfigDict(from_attributes=True)
