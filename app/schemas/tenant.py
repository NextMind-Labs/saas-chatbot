from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TenantResponse(BaseModel):
    id: int
    name: str
    slug: str
    is_active: bool
    assistant_name: str
    welcome_message: str
    instructions: str
    support_contact: str
    max_documents: int
    max_storage_mb: int
    monthly_messages: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenantUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    assistant_name: str | None = Field(default=None, max_length=80)
    welcome_message: str | None = Field(default=None, max_length=500)
    # Short on purpose: every extra token is read by the CPU on every question.
    instructions: str | None = Field(default=None, max_length=1000)
    support_contact: str | None = Field(default=None, max_length=200)
