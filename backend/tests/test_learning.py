from app.learning.revision_planner import allocate_sprint_slot_days
from app.learning.weakness_engine import is_weak_accuracy
from app.services.analytics_service import calculate_readiness


def test_accuracy_below_60_percent_is_weak_and_boundary_is_not():
    assert is_weak_accuracy(59.9)
    assert not is_weak_accuracy(60.0)


def test_readiness_averages_tested_scores_across_all_topics():
    assert calculate_readiness([80.0, 60.0], total_topics=3) == 46.7
    assert calculate_readiness([], total_topics=0) == 0.0


def test_sprint_slots_are_allocated_sequentially_by_day():
    assert allocate_sprint_slot_days(total_slots=7, slots_per_day=3) == [1, 1, 1, 2, 2, 2, 3]
    assert allocate_sprint_slot_days(total_slots=0, slots_per_day=3) == []
