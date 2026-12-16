from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.public_errors import safe_document_error_message


class TopicOut(BaseModel):
    id: int
    name: str
    summary: str | None = None

    model_config = {"from_attributes": True}


class DocumentOut(BaseModel):
    id: int
    title: str
    filename: str
    page_count: int
    chunk_count: int
    status: str
    error_message: str | None = None
    created_at: datetime

    @field_validator("error_message", mode="before")
    @classmethod
    def sanitize_error_message(cls, value: object) -> str | None:
        return safe_document_error_message(value)

    model_config = {"from_attributes": True}


class DocumentDetailOut(DocumentOut):
    topics: list[TopicOut] = Field(default_factory=list)
