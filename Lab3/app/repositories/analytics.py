"""Queries over hourly aggregates."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models import HourlyAggregate, Measurement, SensorNode
from app.models.enums import Metric
from app.repositories.base import BaseRepository

# PostgreSQL accepts at most 65 535 bind parameters in one statement;
# an aggregate row has 10 columns, so 1 000 rows stay well below the limit.
UPSERT_CHUNK_ROWS = 1000

AGGREGATE_VALUE_COLUMNS = (
    "sample_count",
    "min_value",
    "max_value",
    "mean_value",
    "median_value",
    "std_value",
    "completeness",
)


@dataclass(frozen=True)
class PlotHour:
    """Hourly statistics of one metric combined over all nodes of a plot."""

    hour_start: datetime
    sample_count: int
    minimum: float | None
    maximum: float | None
    mean: float | None
    completeness: float


def _as_float(value: Any) -> float | None:
    return None if value is None else float(value)


def _weighted_mean() -> ColumnElement:
    """Mean over several nodes weighted by their number of readings."""
    return func.sum(HourlyAggregate.mean_value * HourlyAggregate.sample_count) / func.nullif(
        func.sum(HourlyAggregate.sample_count), 0
    )


class AggregateRepository(BaseRepository[HourlyAggregate]):
    model = HourlyAggregate

    def upsert(self, rows: Sequence[dict[str, Any]]) -> None:
        """Insert aggregates or overwrite existing ones, so recalculation is idempotent."""
        for first in range(0, len(rows), UPSERT_CHUNK_ROWS):
            statement = pg_insert(HourlyAggregate).values(
                list(rows[first : first + UPSERT_CHUNK_ROWS])
            )
            statement = statement.on_conflict_do_update(
                index_elements=[
                    HourlyAggregate.node_id,
                    HourlyAggregate.metric,
                    HourlyAggregate.hour_start,
                ],
                set_={column: statement.excluded[column] for column in AGGREGATE_VALUE_COLUMNS},
            )
            self.db.execute(statement)

    def plot_hourly(
        self, plot_id: uuid.UUID, metric: Metric, start: datetime, end: datetime
    ) -> list[PlotHour]:
        """Combine node aggregates of a plot hour by hour.

        The plot mean is weighted by the number of readings, so a node that
        missed half of its readings does not count as much as a complete one.
        """
        query = (
            select(
                HourlyAggregate.hour_start,
                func.sum(HourlyAggregate.sample_count),
                func.min(HourlyAggregate.min_value),
                func.max(HourlyAggregate.max_value),
                _weighted_mean(),
                func.avg(HourlyAggregate.completeness),
            )
            .join(SensorNode, SensorNode.id == HourlyAggregate.node_id)
            .where(
                SensorNode.plot_id == plot_id,
                HourlyAggregate.metric == metric,
                HourlyAggregate.hour_start >= start,
                HourlyAggregate.hour_start < end,
            )
            .group_by(HourlyAggregate.hour_start)
            .order_by(HourlyAggregate.hour_start)
        )
        return [
            PlotHour(
                hour_start=hour,
                sample_count=int(count),
                minimum=_as_float(minimum),
                maximum=_as_float(maximum),
                mean=_as_float(mean),
                completeness=float(completeness),
            )
            for hour, count, minimum, maximum, mean, completeness in self.db.execute(query)
        ]

    def farm_plot_means(
        self, farm_id: uuid.UUID, metric: Metric, start: datetime, end: datetime
    ) -> dict[datetime, dict[uuid.UUID, float]]:
        """Hourly mean of every plot of a farm: ``{hour: {plot_id: mean}}``.

        Hours and plots without readings are absent, so they never take part
        in a comparison as zeros.
        """
        query = (
            select(SensorNode.plot_id, HourlyAggregate.hour_start, _weighted_mean())
            .join(SensorNode, SensorNode.id == HourlyAggregate.node_id)
            .where(
                SensorNode.farm_id == farm_id,
                SensorNode.plot_id.is_not(None),
                HourlyAggregate.metric == metric,
                HourlyAggregate.hour_start >= start,
                HourlyAggregate.hour_start < end,
                HourlyAggregate.sample_count > 0,
            )
            .group_by(SensorNode.plot_id, HourlyAggregate.hour_start)
        )
        means: dict[datetime, dict[uuid.UUID, float]] = {}
        for plot_id, hour, mean in self.db.execute(query):
            means.setdefault(hour, {})[plot_id] = float(mean)
        return means

    def node_hourly(
        self, node_id: uuid.UUID, metric: Metric, start: datetime, end: datetime
    ) -> list[HourlyAggregate]:
        """Aggregates of one node and metric in [start, end), oldest first."""
        return self.list(
            HourlyAggregate.node_id == node_id,
            HourlyAggregate.metric == metric,
            HourlyAggregate.hour_start >= start,
            HourlyAggregate.hour_start < end,
            order_by=[HourlyAggregate.hour_start],
        )


class ReadingWindowRepository(BaseRepository[Measurement]):
    """Readings of a node needed for aggregation."""

    model = Measurement

    def first_measured_at(self, node_id: uuid.UUID) -> datetime | None:
        """Time of the oldest stored reading: hours before it are not "missing", just unknown."""
        return self.db.scalar(
            select(func.min(Measurement.measured_at)).where(Measurement.node_id == node_id)
        )

    def reliable_readings(
        self, node_id: uuid.UUID, start: datetime, end: datetime, unreliable_flags: int
    ) -> list[Measurement]:
        """Readings in [start, end) without the given quality flags, oldest first."""
        return self.list(
            Measurement.node_id == node_id,
            Measurement.measured_at >= start,
            Measurement.measured_at < end,
            Measurement.quality_flags.op("&")(unreliable_flags) == 0,
            order_by=[Measurement.measured_at],
        )

    def flagged_times(
        self, node_id: uuid.UUID, start: datetime, end: datetime, flags: int
    ) -> list[datetime]:
        """Times of readings in [start, end) that carry any of the given quality flags."""
        query = select(Measurement.measured_at).where(
            Measurement.node_id == node_id,
            Measurement.measured_at >= start,
            Measurement.measured_at < end,
            Measurement.quality_flags.op("&")(flags) != 0,
        )
        return list(self.db.scalars(query))
