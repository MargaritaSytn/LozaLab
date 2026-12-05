"""Unit tests of the priority formula (BL-5) and the repeat check (BL-6)."""

from datetime import timedelta

import pytest

from app.models.enums import TaskPriority
from app.services.priority import (
    EventInput,
    RepeatPolicy,
    compute_priority,
    duration_factor,
    is_repeat_suppressed,
    priority_level,
    recency_factor,
)

DRY_SOIL = EventInput(event_id=1, rule_code="R-01", weight=40, severity=0.8, duration_h=12)
SHARP_CHANGE = EventInput(event_id=2, rule_code="R-06", weight=15, severity=0.55, duration_h=2)

POLICY = RepeatPolicy(quiet_period=timedelta(hours=24), min_rise=0.3)


def test_coefficients():
    assert (duration_factor(0), duration_factor(12), duration_factor(48)) == (1, 1.5, 2)
    assert recency_factor(None) == 1.5  # never checked
    assert (recency_factor(0), recency_factor(7), recency_factor(30)) == (1, 1.25, 1.5)


@pytest.mark.parametrize(
    ("score", "level"),
    [
        (60, TaskPriority.CRITICAL),
        (59.99, TaskPriority.HIGH),
        (35, TaskPriority.HIGH),
        (15, TaskPriority.MEDIUM),
        (14.99, TaskPriority.LOW),
    ],
)
def test_priority_levels(score, level):
    assert priority_level(score) == level


def test_priority_of_two_events():
    # Σ wᵢ·sᵢ·kᵢ = 40·0.8·1.5 + 15·0.55·(1 + 2/24) = 48 + 8.94 = 56.94
    never_checked = compute_priority([DRY_SOIL, SHARP_CHANGE], None, importance=1.0)
    assert never_checked.score == pytest.approx(85.41, abs=0.01)  # Kd = 1.5
    assert never_checked.level == TaskPriority.CRITICAL

    just_checked_young_vines = compute_priority([DRY_SOIL, SHARP_CHANGE], 0, importance=0.8)
    assert just_checked_young_vines.score == pytest.approx(45.55, abs=0.01)
    assert just_checked_young_vines.level == TaskPriority.HIGH


def test_priority_is_capped_and_explained():
    many = [DRY_SOIL] * 5
    priority = compute_priority(many, None, importance=1.2)
    assert priority.score == 100
    breakdown = priority.breakdown()
    assert breakdown["recency_factor"] == 1.5 and breakdown["importance_factor"] == 1.2
    assert breakdown["events"][0] == {
        "ref": "E-1",
        "rule_code": "R-01",
        "weight": 40,
        "severity": 0.8,
        "duration_factor": 1.5,
        "contribution": 48.0,
    }


def test_repeat_check_after_inspection():
    two_hours = timedelta(hours=2)
    assert is_repeat_suppressed(0.5, 0.7, two_hours, POLICY)  # not worse enough
    assert not is_repeat_suppressed(0.5, 0.8, two_hours, POLICY)  # +0.3: a new task is needed
    assert not is_repeat_suppressed(0.5, 0.5, timedelta(hours=25), POLICY)  # quiet period is over
    assert not is_repeat_suppressed(None, 0.5, two_hours, POLICY)  # the rule was not checked
