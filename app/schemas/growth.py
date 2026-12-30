from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


def _text(low: int, high: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=low, max_length=high)
    ]


class QAFields(BaseModel):
    question: _text(3, 500)
    answer: _text(2, 3000)


class QACreate(QAFields):
    message_id: int | None = None


class QAResponse(BaseModel):
    id: int
    question: str
    answer: str
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LeadCreate(BaseModel):
    name: _text(2, 120)
    contact: _text(5, 200)
    note: _text(0, 1000) = ""
    conversation_id: int | None = None


class LeadUpdate(BaseModel):
    is_done: bool


class LeadResponse(BaseModel):
    id: int
    name: str
    contact: str
    note: str
    conversation_id: int | None
    is_done: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MFACode(BaseModel):
    code: str = Field(min_length=6, max_length=10)


class MFADisable(MFACode):
    password: str = Field(max_length=128)
