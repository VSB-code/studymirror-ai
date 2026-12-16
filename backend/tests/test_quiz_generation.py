from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import ValidationError

from app.schemas.quiz import QuizAttemptRequest
from app.services import quiz_service
from app.services.quiz_service import GeneratedMCQ, _normalize_options, _quiz_schema_for_count


def valid_question(**overrides):
    values = {
        "topic_id": 4,
        "prompt": "Which structure preserves key ordering?",
        "options": ["A. Heap", "B. B-tree", "C. Stack", "D. Queue"],
        "correct_answer": "b",
        "explanation": "A B-tree stores keys in sorted order.",
        "source_page": 2,
    }
    values.update(overrides)
    return values


def test_generated_quiz_question_requires_four_distinct_options_and_valid_answer():
    question = GeneratedMCQ.model_validate(valid_question())
    assert question.correct_answer == "B"

    with pytest.raises(ValidationError):
        GeneratedMCQ.model_validate(valid_question(options=["A. Same", "B. Same", "C. Third", "D. Fourth"]))
    with pytest.raises(ValidationError):
        GeneratedMCQ.model_validate(valid_question(correct_answer="E"))
    with pytest.raises(ValidationError):
        GeneratedMCQ.model_validate(valid_question(options=["one", "two", "three"]))


def test_option_normalization_preserves_label_meaning_and_numbers_unlabelled_options():
    assert _normalize_options(["D) fourth", "B) second", "A) first", "C) third"]) == [
        "A. first", "B. second", "C. third", "D. fourth",
    ]
    assert _normalize_options(["first", "second", "third", "fourth"]) == [
        "A. first", "B. second", "C. third", "D. fourth",
    ]


def test_generated_quiz_schema_enforces_requested_count():
    schema = _quiz_schema_for_count(2)
    question = valid_question()
    schema.model_validate({"title": "Practice", "questions": [question, question]})

    with pytest.raises(ValidationError):
        schema.model_validate({"title": "Practice", "questions": [question]})


@pytest.mark.asyncio
async def test_repeated_quiz_submission_returns_saved_result_without_updating_progress(monkeypatch):
    question = SimpleNamespace(
        id=20,
        topic_id=4,
        correct_answer="B",
        explanation="The notes identify this as the correct choice.",
        source_page=3,
    )
    quiz = SimpleNamespace(id=10, document_id=2, questions=[question])
    topic = SimpleNamespace(id=4, name="Networks")
    saved_answer = SimpleNamespace(question_id=20, selected_answer="B", is_correct=True)
    saved_attempt = SimpleNamespace(
        id=50,
        score=100.0,
        correct_count=1,
        total_questions=1,
        answers=[saved_answer],
    )
    progress = SimpleNamespace(topic_id=4, accuracy=100.0, total_attempts=2)

    class FakeResult:
        def __init__(self, value):
            self.value = value

        def scalar_one_or_none(self):
            return self.value

        def scalars(self):
            return SimpleNamespace(all=lambda: self.value)

    db = SimpleNamespace(
        execute=AsyncMock(side_effect=[
            FakeResult(quiz),
            FakeResult([topic]),
            FakeResult(saved_attempt),
            FakeResult([progress]),
        ]),
        add=Mock(),
    )
    update_progress = AsyncMock(side_effect=AssertionError("progress must not be incremented twice"))
    monkeypatch.setattr(quiz_service, "update_topic_progress", update_progress)

    result = await quiz_service.submit_quiz_attempt(
        db,
        user_id=1,
        payload=QuizAttemptRequest(quiz_id=10, answers=[{"question_id": 20, "selected_answer": "B"}]),
    )

    assert result.attempt_id == 50
    assert result.score == 100.0
    assert result.graded_questions[0].is_correct
    assert db.execute.await_count == 4
    db.add.assert_not_called()
    update_progress.assert_not_awaited()
