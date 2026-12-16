from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class TopicProgressOut(BaseModel):
    topic_id: int
    topic_name: str
    document_id: int
    document_title: str
    source_pages: list[int]
    total_attempts: int
    correct_attempts: int
    accuracy: float
    is_weak: bool
    status: Literal["weak", "strong", "untested", "needs_review"]


class WeaknessAnalyticsResponse(BaseModel):
    total_topics: int
    weak_count: int
    strong_count: int
    untested_count: int
    needs_review_count: int
    weakness_threshold: float
    minimum_attempts: int
    average_accuracy: float | None
    tested_topic_mastery: float | None
    topic_coverage: float
    tested_topic_count: int
    exam_readiness: float | None = Field(
        deprecated=True,
        description="Deprecated compatibility alias for tested_topic_mastery; not an exam prediction.",
    )
    topics: list[TopicProgressOut]


class WeeklyActivityDay(BaseModel):
    day: date
    quiz_attempts: int
    average_quiz_score: float | None


class WeeklyActivityResponse(BaseModel):
    total_attempts: int
    average_quiz_score: float | None
    days: list[WeeklyActivityDay]


class SprintPlanRequest(BaseModel):
    document_id: int
    exam_date: date
    daily_hours: float | None = Field(default=None, ge=0.5, le=12.0)


class SprintItemOut(BaseModel):
    id: int
    topic_id: int
    topic_name: str
    accuracy: float | None
    is_weak: bool
    day_number: int
    scheduled_date: date
    duration_minutes: int
    priority: str
    focus_chunk_ids: list[int]
    focus_pages: list[int]
    completed: bool


class SprintDayOut(BaseModel):
    day_number: int
    scheduled_date: date
    total_minutes: int
    items: list[SprintItemOut]


class SprintPlanResponse(BaseModel):
    plan_id: int
    document_id: int
    document_title: str
    exam_date: date
    daily_hours: float
    days_remaining: int
    days: list[SprintDayOut]


class ToggleItemResponse(BaseModel):
    item_id: int
    completed: bool
