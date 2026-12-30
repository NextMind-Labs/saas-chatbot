from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


Question = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class ChatRequest(BaseModel):
    question: Question
    conversation_id: int | None = None
    top_k: int | None = Field(default=None, ge=1, le=10)
    document_ids: list[int] | None = Field(default=None, max_length=50)


class SourceItem(BaseModel):
    index: int
    document_id: int
    filename: str
    page: int | None
    score: float
    snippet: str
    cited: bool


class ChatResponse(BaseModel):
    conversation_id: int | None
    message_id: int | None
    answer: str
    sources: list[SourceItem]
    grounded: bool
    model: str | None
    cached: bool = False
    latency_ms: int | None = None


class ConversationResponse(BaseModel):
    id: int
    title: str
    channel: str
    external_user_id: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    id: int
    role: str
    content: str
    sources: list[SourceItem] | None
    grounded: bool | None
    feedback: int | None
    latency_ms: int | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
