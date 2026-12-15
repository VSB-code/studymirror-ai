from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class CitationOut(BaseModel):
    chunk_id: int
    page_number: int
    snippet: str


class ChatAskRequest(BaseModel):
    document_id: int = Field(gt=0)
    question: str = Field(min_length=2, max_length=2000)
    conversation_id: int | None = Field(default=None, gt=0)
    simplify: bool | None = None

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Question must contain at least 2 non-space characters")
        return value


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    citations: list[CitationOut] = Field(default_factory=list)
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatAskResponse(BaseModel):
    conversation_id: int
    answer: str
    citations: list[CitationOut]
