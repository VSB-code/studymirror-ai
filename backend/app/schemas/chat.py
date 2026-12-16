from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

BuddyMode = Literal["learn", "solve", "real_life", "test"]


class CitationOut(BaseModel):
    chunk_id: int
    page_number: int
    snippet: str


class ChatAskRequest(BaseModel):
    document_id: int = Field(gt=0)
    question: str = Field(min_length=2, max_length=2000)
    conversation_id: int | None = Field(default=None, gt=0)
    simplify: bool | None = None
    mode: BuddyMode = "learn"
    language: str | None = None

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Question must contain at least 2 non-space characters")
        return value


class ChatStreamRequest(BaseModel):
    question: str = Field(min_length=1, max_length=3000)
    document_id: int | None = None
    conversation_id: int | None = None
    mode: BuddyMode = "learn"
    grounded: bool = True
    simplify: bool = False
    language: str | None = None


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    citations: list[CitationOut] = Field(default_factory=list)
    status: str = "completed"
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationSummaryOut(BaseModel):
    id: int
    document_id: int | None
    title: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatAskResponse(BaseModel):
    conversation_id: int
    answer: str
    citations: list[CitationOut]
    provider_metadata: dict | None = None
