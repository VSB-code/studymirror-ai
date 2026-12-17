from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.ai.generation import answer_generator
from app.ai.generation.prompts import NOT_FOUND_MESSAGE
from app.ai.ingestion.chunker import ChunkPayload
from app.ai.providers.base import ProviderResult
from app.ai.retrieval.hybrid_search import ScoredChunk
from app.learning import revision_planner, topic_analyzer
from app.learning.topic_analyzer import ExtractedTopic, TopicListSchema
from app.models.learning_progress import RevisionPlan, RevisionPlanItem
from app.models.quiz import Question, Quiz
from app.services import quiz_service
from app.services.quiz_service import GeneratedMCQ, _quiz_schema_for_count
from app.schemas.quiz import QuizAttemptRequest


class FakeResult:
    def __init__(self, value=None, *, rows=None):
        self.value = value
        self.rows = rows

    def scalar_one_or_none(self):
        return self.value

    def scalars(self):
        return SimpleNamespace(all=lambda: self.value)

    def all(self):
        return self.rows


def _generated_question(*, source_page=2):
    return GeneratedMCQ.model_validate(
        {
            "topic_id": 4,
            "prompt": "Which process stores light energy?",
            "options": ["A. Photosynthesis", "B. Respiration", "C. Diffusion", "D. Osmosis"],
            "correct_answer": "A",
            "explanation": "The excerpt says photosynthesis stores light energy.",
            "source_page": source_page,
        }
    )


@pytest.mark.asyncio
async def test_grounded_pdf_answer_keeps_verified_page_citation_and_off_syllabus_refusal(monkeypatch):
    chunk = SimpleNamespace(id=17, page_number=2, content="Photosynthesis stores light energy as chemical energy.")
    retrieved = [ScoredChunk(chunk=chunk, rrf_score=0.05, vector_similarity=0.9)]
    completion = ProviderResult(
        value=answer_generator.GroundedAnswerSchema(
            found_in_materials=True,
            answer="Photosynthesis stores light energy as chemical energy (Page 2).",
            cited_chunk_ids=[17],
        ),
        provider="gemini",
        model="gemini-test",
    )
    generate = AsyncMock(return_value=completion)
    monkeypatch.setattr(answer_generator, "generate_structured_with_metadata", generate)

    answer, citations, metadata = await answer_generator.generate_grounded_answer(
        question="What does photosynthesis store?",
        retrieved_chunks=retrieved,
    )
    assert answer.endswith("(Page 2).")
    assert citations[0]["chunk_id"] == 17
    assert citations[0]["page_number"] == 2
    assert metadata["provider"] == "gemini"

    generate.return_value = ProviderResult(
        value=answer_generator.GroundedAnswerSchema(
            found_in_materials=False,
            answer=NOT_FOUND_MESSAGE,
            cited_chunk_ids=[],
        ),
        provider="gemini",
        model="gemini-test",
    )
    answer, citations, _ = await answer_generator.generate_grounded_answer(
        question="What is the capital of France?",
        retrieved_chunks=retrieved,
    )
    assert answer == NOT_FOUND_MESSAGE
    assert citations == []


@pytest.mark.asyncio
async def test_quiz_generation_uses_validated_questions_topics_and_source_pages(monkeypatch):
    topic = SimpleNamespace(id=4, name="Photosynthesis")
    document = SimpleNamespace(id=2, title="Plant Biology", status="ready", topics=[topic])
    chunk = SimpleNamespace(
        id=20,
        topic_id=4,
        page_number=2,
        chunk_index=0,
        content="Photosynthesis stores light energy as chemical energy.",
    )
    generated = _quiz_schema_for_count(3).model_validate(
        {"title": "Light Energy", "questions": [_generated_question() for _ in range(3)]}
    )
    monkeypatch.setattr(quiz_service, "generate_structured", AsyncMock(return_value=generated))

    class FakeDB:
        def __init__(self):
            self.added = []
            self.execute = AsyncMock(side_effect=[FakeResult(document), FakeResult([chunk])])

        def add(self, item):
            self.added.append(item)

        async def flush(self):
            for item in self.added:
                if isinstance(item, Quiz):
                    item.id = 30
                    item.created_at = datetime.now()

        async def commit(self):
            for index, item in enumerate(self.added, start=100):
                if isinstance(item, Question):
                    item.id = index

        async def refresh(self, _item):
            return None

    db = FakeDB()
    result = await quiz_service.generate_quiz_for_document(
        db,
        user_id=1,
        document_id=2,
        num_questions=3,
    )

    assert result.id == 30
    assert result.title == "Light Energy"
    assert len(result.questions) == 3
    assert all(item.topic_name == "Photosynthesis" and item.source_page == 2 for item in result.questions)
    assert result.questions[0].options == ["A. Photosynthesis", "B. Respiration", "C. Diffusion", "D. Osmosis"]


@pytest.mark.asyncio
async def test_quiz_submission_grades_answers_and_returns_explanations(monkeypatch):
    quiz = SimpleNamespace(
        id=30,
        document_id=2,
        questions=[
            SimpleNamespace(id=41, topic_id=4, correct_answer="A", explanation="A matches the notes.", source_page=2),
            SimpleNamespace(id=42, topic_id=4, correct_answer="B", explanation="B is stated on page 3.", source_page=3),
        ],
    )
    topic = SimpleNamespace(id=4, name="Photosynthesis")

    class FakeDB:
        def __init__(self):
            self.added = []
            self.execute = AsyncMock(side_effect=[
                FakeResult(quiz),
                FakeResult([topic]),
                FakeResult(None),
                FakeResult(None),
            ])

        def add(self, item):
            self.added.append(item)

        async def flush(self):
            for item in self.added:
                if item.__class__.__name__ == "QuizAttempt":
                    item.id = 55

        async def commit(self):
            return None

    monkeypatch.setattr(quiz_service, "update_topic_progress", AsyncMock(return_value=[]))
    result = await quiz_service.submit_quiz_attempt(
        FakeDB(),
        user_id=1,
        payload=QuizAttemptRequest(
            quiz_id=30,
            answers=[
                {"question_id": 41, "selected_answer": "A"},
                {"question_id": 42, "selected_answer": "D"},
            ],
        ),
    )

    assert result.score == 50.0
    assert result.correct_count == 1
    assert result.total_questions == 2
    assert [question.is_correct for question in result.graded_questions] == [True, False]
    assert result.graded_questions[1].explanation == "B is stated on page 3."


@pytest.mark.asyncio
async def test_topic_extraction_validates_gemini_output_and_uses_safe_fallback(monkeypatch, caplog):
    chunks = [ChunkPayload(page_number=1, chunk_index=0, content="Photosynthesis uses chlorophyll.")]
    valid = TopicListSchema(
        topics=[ExtractedTopic(name="Plant Biology", summary="Light conversion.", keywords=["chlorophyll"])]
    )
    generate = AsyncMock(return_value=valid)
    monkeypatch.setattr(topic_analyzer, "generate_structured", generate)

    result = await topic_analyzer.extract_topics("Plants", chunks)
    assert [item.name for item in result] == ["Plant Biology"]

    generate.side_effect = ValueError("private student excerpt")
    result = await topic_analyzer.extract_topics("Plants", chunks)
    assert [item.name for item in result] == ["General"]
    assert "private student excerpt" not in caplog.text


@pytest.mark.asyncio
async def test_exam_sprint_generation_schedules_weak_topics_with_source_chunks(monkeypatch):
    document = SimpleNamespace(id=2, status="ready")
    user = SimpleNamespace(default_daily_hours=1.0, preferred_session_minutes=30)
    topics = [SimpleNamespace(id=4), SimpleNamespace(id=5)]
    progress = [
        SimpleNamespace(topic_id=4, accuracy=40.0, total_attempts=2),
        SimpleNamespace(topic_id=5, accuracy=80.0, total_attempts=2),
    ]

    class FakeDB:
        def __init__(self):
            self.added = []
            self.execute = AsyncMock(side_effect=[
                FakeResult(document),
                FakeResult(user),
                FakeResult(topics),
                FakeResult(progress),
                FakeResult(rows=[(201, 4), (202, 5)]),
            ])

        def add(self, item):
            self.added.append(item)

        async def flush(self):
            for item in self.added:
                if isinstance(item, RevisionPlan):
                    item.id = 60

        async def commit(self):
            return None

        async def refresh(self, _item):
            return None

    db = FakeDB()
    plan = await revision_planner.build_and_save_sprint_plan(
        db,
        user_id=1,
        document_id=2,
        exam_date=date.today() + timedelta(days=2),
        daily_hours=1.0,
    )
    items = [item for item in db.added if isinstance(item, RevisionPlanItem)]

    assert plan.id == 60
    assert [item.topic_id for item in items] == [4, 5, 4, 4]
    assert [item.day_number for item in items] == [1, 1, 2, 2]
    assert items[0].priority == "high"
    assert items[0].focus_chunk_ids == [201]
    assert len(items) == 4
