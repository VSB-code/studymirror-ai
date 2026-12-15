from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

OptionLetter = Literal["A", "B", "C", "D"]


class QuestionOut(BaseModel):
    id: int
    topic_id: int | None
    topic_name: str
    prompt: str
    options: list[str]
    source_page: int | None = None


class QuizOut(BaseModel):
    id: int
    document_id: int
    title: str
    created_at: datetime
    questions: list[QuestionOut]


class QuizSummaryOut(BaseModel):
    id: int
    document_id: int
    title: str
    question_count: int
    created_at: datetime


class QuizAnswerIn(BaseModel):
    question_id: int
    selected_answer: OptionLetter


class QuizAttemptRequest(BaseModel):
    quiz_id: int
    answers: list[QuizAnswerIn] = Field(min_length=1)


class GradedQuestionOut(BaseModel):
    question_id: int
    topic_id: int | None
    topic_name: str
    selected_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str
    source_page: int | None = None


class WeakTopicOut(BaseModel):
    topic_id: int
    topic_name: str
    accuracy: float
    total_attempts: int
    is_weak: bool


class QuizAttemptResponse(BaseModel):
    attempt_id: int
    quiz_id: int
    score: float
    correct_count: int
    total_questions: int
    graded_questions: list[GradedQuestionOut]
    weak_topics: list[WeakTopicOut]
