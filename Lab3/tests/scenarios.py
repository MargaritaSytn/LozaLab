"""Shared test data: readings of a plot and a run of the processing steps."""

from datetime import UTC, datetime, timedelta

from app.db.session import SessionLocal
from app.services.aggregation_service import AggregationService, floor_hour
from app.services.detection_service import DetectionService, EvaluationResult
from app.services.task_planning_service import PlanningResult, TaskPlanningService

# Scenarios lie in the past, so the node's real "last seen" time is after them
# and the silence check of R-09 does not interfere.
BASE = floor_hour(datetime.now(UTC)) - timedelta(hours=12)
PROCESSED_HOURS = 48


def readings(first_seq: int, start: datetime, count: int, soil: float) -> list[dict]:
    """Quarter-hour readings with a little natural noise, so no sensor looks frozen."""
    return [
        {
            "seq_no": first_seq + index,
            "measured_at": (start + timedelta(minutes=15 * index)).isoformat(),
            "soil_moisture_pct": soil + (index % 2) * 0.4,
            "air_temperature_c": 20 + (index % 3),
            "air_humidity_pct": 60 + (index % 2),
            "leaf_is_wet": False,
        }
        for index in range(count)
    ]


def detect(farm_id: str, now: datetime) -> EvaluationResult:
    """Aggregate the last two days and evaluate the rules."""
    with SessionLocal() as db:
        AggregationService(db).aggregate_farm(farm_id, now - timedelta(hours=PROCESSED_HOURS), now)
        return DetectionService(db).evaluate_farm(farm_id, now)


def plan(farm_id: str, now: datetime) -> PlanningResult:
    with SessionLocal() as db:
        return TaskPlanningService(db).plan_farm(farm_id, now)
