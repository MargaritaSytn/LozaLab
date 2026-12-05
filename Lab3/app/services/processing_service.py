"""The processing chain: aggregates → rules → inspection tasks (IR-6, IR-8, IR-9)."""

import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Farm
from app.repositories.entities import FarmRepository
from app.services.aggregation_service import AggregationService
from app.services.detection_service import DetectionService
from app.services.settings_service import SettingsService
from app.services.task_planning_service import TaskPlanningService

logger = logging.getLogger(__name__)


@dataclass
class FarmProcessingReport:
    """What one run changed in one farm."""

    farm_id: uuid.UUID
    aggregate_rows: int = 0
    events_created: int = 0
    events_updated: int = 0
    events_closed: int = 0
    tasks_created: int = 0
    tasks_updated: int = 0
    repeats_suppressed: int = 0
    notifications: int = 0
    skipped_rules: list[str] = field(default_factory=list)
    failed: bool = False

    def as_dict(self) -> dict:
        return asdict(self)


class ProcessingService:
    """Runs the chain for every farm; a failure in one farm does not stop the others."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.farms = FarmRepository(db)

    def run_all(self, now: datetime) -> list[FarmProcessingReport]:
        farms = self.farms.list(order_by=[Farm.name])
        return [self.run_farm(farm.id, now) for farm in farms]

    def run_farm(self, farm_id: uuid.UUID, now: datetime) -> FarmProcessingReport:
        """Recalculate the recent window of one farm; every step is idempotent."""
        report = FarmProcessingReport(farm_id=farm_id)
        window = timedelta(hours=SettingsService(self.db).current().detection_window_h)
        try:
            report.aggregate_rows = AggregationService(self.db).aggregate_farm(
                farm_id, now - window, now
            )
            events = DetectionService(self.db).evaluate_farm(farm_id, now)
            tasks = TaskPlanningService(self.db).plan_farm(farm_id, now)
        except SQLAlchemyError:
            # The next run repeats the same window, so nothing is lost by skipping this one.
            self.db.rollback()
            logger.exception("Processing of farm %s failed", farm_id)
            report.failed = True
            return report
        report.events_created = events.created
        report.events_updated = events.updated
        report.events_closed = events.closed
        report.skipped_rules = events.skipped_rules
        report.tasks_created = tasks.created
        report.tasks_updated = tasks.updated
        report.repeats_suppressed = tasks.suppressed
        report.notifications = tasks.notified
        return report
