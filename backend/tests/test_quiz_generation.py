import pytest
from pydantic import ValidationError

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
