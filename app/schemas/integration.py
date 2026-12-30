import re
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.chat import Question

EventName = Literal["document.indexed", "document.failed", "question.unanswered", "lead.created"]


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
    starters: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]] = Field(
        default=[], max_length=4
    )
    collect_leads: bool = True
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


class WebsiteUpdate(BaseModel):
    exclude_paths: list[str] | None = Field(default=None, max_length=50)
    every_hours: int | None = Field(default=None, ge=1, le=168)
    max_pages: int | None = Field(default=None, ge=1, le=500)
    is_active: bool | None = None

    @field_validator("exclude_paths")
    @classmethod
    def _paths(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = ["/" + v.strip().strip("/") for v in value if v.strip().strip("/")]
        if any(len(v) > 200 for v in cleaned):
            raise ValueError("A path is too long")
        return list(dict.fromkeys(cleaned))


class WebsiteFields(WebsiteUpdate):
    url: str = Field(min_length=4, max_length=300)
    exclude_paths: list[str] = Field(default=[], max_length=50)
    every_hours: int = Field(default=6, ge=1, le=168)
    max_pages: int = Field(default=100, ge=1, le=500)
    is_active: bool = True


class WebsiteResponse(BaseModel):
    id: int
    url: str
    exclude_paths: list[str]
    every_hours: int
    max_pages: int
    is_active: bool
    status: str
    last_error: str | None
    last_result: dict | None
    last_synced_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class WebhookCreate(BaseModel):
    url: str = Field(max_length=500)
    events: list[EventName] = Field(min_length=1, max_length=4)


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

    @field_validator("external_id")
    @classmethod
    def _not_reserved(cls, value: str) -> str:
        if value.startswith(("qa:", "site:")):
            raise ValueError("ids starting with qa: or site: are reserved")
        return value


class WidgetSessionResponse(BaseModel):
    token: str
    expires_in: int


class WidgetChatRequest(BaseModel):
    question: Question
    conversation_id: int | None = None


class WidgetFeedback(BaseModel):
    message_id: int
    value: Literal[1, -1]


class FeedbackRequest(BaseModel):
    value: Literal[1, -1]
