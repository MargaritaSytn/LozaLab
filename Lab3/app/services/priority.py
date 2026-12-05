"""Priority of an inspection task (Vision & Scope, BL-5) and the repeat check of BL-6.

P = min(100, Kd · Kv · Σ wᵢ · sᵢ · kᵢ), where
kᵢ = 1 + min(Dᵢ / 24, 1)       — a longer event matters more,
Kd = 1 + 0.5 · min(Td / 14, 1) — a plot not checked for long matters more,
Kv ∈ [0.8; 1.2]                — importance of the plot set by the owner.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from app.models.enums import TaskPriority

MAX_PRIORITY = 100.0
DURATION_SATURATION_H = 24.0
RECENCY_SATURATION_DAYS = 14.0
RECENCY_MAX_BONUS = 0.5
SCORE_DIGITS = 2

# Lower bounds of the priority levels, from the most urgent.
LEVEL_THRESHOLDS: tuple[tuple[float, TaskPriority], ...] = (
    (60.0, TaskPriority.CRITICAL),
    (35.0, TaskPriority.HIGH),
    (15.0, TaskPriority.MEDIUM),
)

# Time to inspect a plot after the task appears; low priority waits for a planned round.
LEVEL_DEADLINES: dict[TaskPriority, timedelta | None] = {
    TaskPriority.CRITICAL: timedelta(hours=12),
    TaskPriority.HIGH: timedelta(hours=24),
    TaskPriority.MEDIUM: timedelta(hours=72),
    TaskPriority.LOW: None,
}


@dataclass(frozen=True)
class RepeatPolicy:
    """BL-6: after a check, the same rule raises a new task within the quiet period
    only if its severity rose by at least ``min_rise`` (set by the administrator)."""

    quiet_period: timedelta
    min_rise: float


@dataclass(frozen=True)
class EventInput:
    """What the priority needs to know about one active event."""

    event_id: int
    rule_code: str
    weight: int
    severity: float
    duration_h: float


@dataclass(frozen=True)
class Contribution:
    """Share of one event in the priority: wᵢ · sᵢ · kᵢ."""

    event_id: int
    rule_code: str
    weight: int
    severity: float
    duration_factor: float
    value: float


@dataclass(frozen=True)
class Priority:
    score: float
    level: TaskPriority
    recency_factor: float
    importance_factor: float
    contributions: list[Contribution]

    def breakdown(self) -> dict:
        """JSON stored with the task, so the agronomist sees why the plot is in the list."""
        return {
            "score": self.score,
            "recency_factor": self.recency_factor,
            "importance_factor": self.importance_factor,
            "events": [
                {
                    "ref": f"E-{item.event_id}",
                    "rule_code": item.rule_code,
                    "weight": item.weight,
                    "severity": item.severity,
                    "duration_factor": item.duration_factor,
                    "contribution": item.value,
                }
                for item in self.contributions
            ],
        }


def duration_factor(duration_h: float) -> float:
    """kᵢ = 1 + min(Dᵢ / 24, 1)."""
    return 1 + min(max(duration_h, 0.0) / DURATION_SATURATION_H, 1.0)


def recency_factor(days_since_check: float | None) -> float:
    """Kd = 1 + 0.5 · min(Td / 14, 1); a plot that was never checked gets the maximum."""
    if days_since_check is None:
        return 1 + RECENCY_MAX_BONUS
    return 1 + RECENCY_MAX_BONUS * min(max(days_since_check, 0.0) / RECENCY_SATURATION_DAYS, 1.0)


def priority_level(score: float) -> TaskPriority:
    for lower_bound, level in LEVEL_THRESHOLDS:
        if score >= lower_bound:
            return level
    return TaskPriority.LOW


def compute_priority(
    events: Sequence[EventInput], days_since_check: float | None, importance: float
) -> Priority:
    """Combine the events of one plot into the priority P with its breakdown."""
    contributions = []
    total = 0.0
    for event in events:
        k = duration_factor(event.duration_h)
        value = event.weight * event.severity * k
        total += value
        contributions.append(
            Contribution(
                event_id=event.event_id,
                rule_code=event.rule_code,
                weight=event.weight,
                severity=event.severity,
                duration_factor=round(k, SCORE_DIGITS),
                value=round(value, SCORE_DIGITS),
            )
        )
    kd = recency_factor(days_since_check)
    score = round(min(MAX_PRIORITY, kd * importance * total), SCORE_DIGITS)
    return Priority(
        score=score,
        level=priority_level(score),
        recency_factor=round(kd, SCORE_DIGITS),
        importance_factor=importance,
        contributions=contributions,
    )


def is_repeat_suppressed(
    previous_severity: float | None,
    new_severity: float,
    since_close: timedelta,
    policy: RepeatPolicy,
) -> bool:
    """BL-6: a recently checked rule stays quiet unless its severity rose enough."""
    if previous_severity is None or since_close >= policy.quiet_period:
        return False
    # Severities have two decimals; rounding keeps 0.5 → 0.8 from being 0.29999….
    return round(new_severity - previous_severity, SCORE_DIGITS) < policy.min_rise
