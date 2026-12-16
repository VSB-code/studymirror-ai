from app.learning.revision_planner import allocate_sprint_slot_days
from app.learning.weakness_engine import classify_topic_status, is_weak_accuracy
from app.services.analytics_service import (
    calculate_average_quiz_score,
    calculate_tested_topic_mastery,
    calculate_topic_coverage,
)


def test_accuracy_below_60_percent_is_weak_and_boundary_is_not():
    assert is_weak_accuracy(59.9, total_attempts=2)
    assert not is_weak_accuracy(60.0, total_attempts=2)


def test_topic_status_requires_two_attempts_before_weak_or_strong():
    assert classify_topic_status(0, 0.0) == "untested"
    assert classify_topic_status(1, 0.0) == "needs_review"
    assert classify_topic_status(1, 100.0) == "needs_review"
    assert not is_weak_accuracy(0.0, total_attempts=1)
    assert classify_topic_status(2, 50.0) == "weak"
    assert classify_topic_status(2, 60.0) == "strong"
    assert classify_topic_status(5, 59.9) == "weak"
    assert classify_topic_status(5, 60.0) == "strong"


def test_tested_topic_mastery_excludes_untested_topics():
    assert calculate_tested_topic_mastery([80.0, 60.0]) == 70.0
    assert calculate_tested_topic_mastery([]) is None


def test_topic_coverage_uses_tested_topics_over_available_topics():
    assert calculate_topic_coverage(tested_topics=2, total_topics=5) == 40.0
    assert calculate_topic_coverage(tested_topics=0, total_topics=5) == 0.0
    assert calculate_topic_coverage(tested_topics=0, total_topics=0) == 0.0


def test_average_quiz_score_is_empty_when_there_are_no_attempts():
    assert calculate_average_quiz_score([80.0, 60.0]) == 70.0
    assert calculate_average_quiz_score([]) is None


def test_sprint_slots_are_allocated_sequentially_by_day():
    assert allocate_sprint_slot_days(total_slots=7, slots_per_day=3) == [1, 1, 1, 2, 2, 2, 3]
    assert allocate_sprint_slot_days(total_slots=0, slots_per_day=3) == []
