from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None
    top_k: int | None = Field(default=None, ge=1, le=10)
    document_ids: list[int] | None = Field(default=None, max_length=50)

    @field_validator("question")
    @classmethod
    def _strip_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question must not be blank")
        return value


class SourceItem(BaseModel):
    index: int
    document_id: int
    filename: str
    page: int | None
    score: float
    snippet: str
    cited: bool


class ChatResponse(BaseModel):
    conversation_id: int
    message_id: int
    answer: str
    sources: list[SourceItem]
    grounded: bool
    model: str | None


class ConversationResponse(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    id: int
    role: str
    content: str
    sources: list[SourceItem] | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
