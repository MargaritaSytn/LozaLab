"""Queries over the whole system used by administrators."""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.models import (
    ConditionEvent,
    Farm,
    FarmMember,
    InspectionTask,
    Measurement,
    Plot,
    SensorNode,
    Summary,
    User,
)
from app.models.enums import EventStatus
from app.models.node import OFFLINE_AFTER_INTERVALS
from app.repositories.entities import OPEN_TASK_STATUSES

DAY = timedelta(days=1)


class SystemStatsRepository:
    """Counters for the activity dashboard; each one is a single aggregate query."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def count(self, model: type, *conditions: ColumnElement[bool]) -> int:
        return int(self.db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0)

    def online_nodes(self, now: datetime) -> int:
        """Nodes heard within three of their own measurement intervals (as ``is_online``)."""
        tolerance = func.make_interval(
            0, 0, 0, 0, 0, 0, SensorNode.measurement_interval_s * OFFLINE_AFTER_INTERVALS
        )
        return self.count(SensorNode, SensorNode.last_seen_at + tolerance > now)

    def last_measurement_at(self) -> datetime | None:
        return self.db.scalar(select(func.max(Measurement.received_at)))

    def open_tasks_by_level(self) -> dict[str, int]:
        query = (
            select(InspectionTask.priority_level, func.count())
            .where(InspectionTask.status.in_(OPEN_TASK_STATUSES))
            .group_by(InspectionTask.priority_level)
        )
        return {level.value: count for level, count in self.db.execute(query)}

    def snapshot(self, now: datetime) -> dict[str, Any]:
        return {
            "users_total": self.count(User),
            "users_active": self.count(User, User.is_active.is_(True)),
            "administrators": self.count(User, User.is_system_admin.is_(True)),
            "farms": self.count(Farm),
            "plots": self.count(Plot),
            "nodes_total": self.count(SensorNode),
            "nodes_online": self.online_nodes(now),
            "measurements_24h": self.count(Measurement, Measurement.received_at >= now - DAY),
            "last_measurement_at": self.last_measurement_at(),
            "active_events": self.count(
                ConditionEvent, ConditionEvent.status == EventStatus.ACTIVE
            ),
            "open_tasks_by_level": self.open_tasks_by_level(),
            "summaries_24h": self.count(Summary, Summary.created_at >= now - DAY),
        }

    def farms_with_counts(self, limit: int, offset: int) -> list[tuple[Farm, int, int, int]]:
        """Farms with the number of members, plots and nodes."""

        def counter(model: type, farm_column: Any) -> Any:
            return (
                select(func.count())
                .select_from(model)
                .where(farm_column == Farm.id)
                .scalar_subquery()
            )

        query = (
            select(
                Farm,
                counter(FarmMember, FarmMember.farm_id),
                counter(Plot, Plot.farm_id),
                counter(SensorNode, SensorNode.farm_id),
            )
            .order_by(Farm.created_at)
            .limit(limit)
            .offset(offset)
        )
        return [tuple(row) for row in self.db.execute(query)]
