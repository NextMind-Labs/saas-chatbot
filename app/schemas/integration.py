import re
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.chat import Question

EventName = Literal["document.indexed", "document.failed", "question.unanswered"]


def normalize_origin(value: str) -> str:
    value = value.strip().lower().rstrip("/")
    parts = urlsplit(value)
    if (
        parts.scheme not in ("https", "http")
        or not parts.hostname
        or parts.path or parts.query or parts.fragment or "@" in parts.netloc or "*" in value
    ):
        raise ValueError(f"'{value}' is not an origin; use the form https://www.example.com")
    return value


class WidgetFields(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    title: str = Field(min_length=1, max_length=80)
    allowed_origins: list[str] = Field(max_length=20)
    color: str = Field(default="#1e64d6", pattern=re.compile(r"^#[0-9a-fA-F]{6}$"))
    show_sources: bool = False
    is_active: bool = True

    @field_validator("allowed_origins")
    @classmethod
    def _origins(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(normalize_origin(v) for v in value))


class WidgetResponse(WidgetFields):
    id: int
    public_key: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WebhookCreate(BaseModel):
    url: str = Field(max_length=500)
    events: list[EventName] = Field(min_length=1, max_length=3)


class WebhookResponse(BaseModel):
    id: int
    url: str
    events: list[str]
    is_active: bool
    last_status: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WebhookCreatedResponse(WebhookResponse):
    secret: str


class ApiChatRequest(BaseModel):
    question: Question
    conversation_id: int | None = None
    # The caller's own id for the end user; conversations are private to it.
    user_id: str | None = Field(default=None, min_length=1, max_length=120)
    document_ids: list[int] | None = Field(default=None, max_length=50)
    stream: bool = False


class TextDocument(BaseModel):
    external_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=20, max_length=1_000_000)


class WidgetSessionResponse(BaseModel):
    token: str
    expires_in: int


class WidgetChatRequest(BaseModel):
    question: Question
    conversation_id: int | None = None


class FeedbackRequest(BaseModel):
    value: Literal[1, -1]
