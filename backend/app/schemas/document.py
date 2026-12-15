from datetime import datetime

from pydantic import BaseModel, Field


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

    model_config = {"from_attributes": True}


class DocumentDetailOut(DocumentOut):
    topics: list[TopicOut] = Field(default_factory=list)
