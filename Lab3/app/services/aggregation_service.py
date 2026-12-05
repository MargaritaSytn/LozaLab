"""Calculation of hourly aggregates from raw readings (Vision & Scope, BL-1)."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.models import Measurement, SensorNode
from app.models.enums import Metric, NodeStatus
from app.models.measurement import QUALITY_SENSOR_ERROR, QUALITY_STUCK
from app.repositories.analytics import AggregateRepository, ReadingWindowRepository
from app.repositories.entities import NodeRepository
from app.services.descriptive_stats import Description, describe

# Reading column of every metric; leaf wetness is stored as a boolean and averaged as 0/1,
# so its hourly mean is the fraction of "wet" readings needed for LWD.
METRIC_FIELDS: dict[Metric, str] = {
    Metric.SOIL_MOISTURE: "soil_moisture_pct",
    Metric.AIR_TEMPERATURE: "air_temperature_c",
    Metric.AIR_HUMIDITY: "air_humidity_pct",
    Metric.LEAF_WETNESS: "leaf_is_wet",
}

# A broken or stuck sensor gives plausible but false numbers, so such readings are skipped.
# Out-of-range values were already replaced with NULL during ingestion.
UNRELIABLE_FLAGS = QUALITY_SENSOR_ERROR | QUALITY_STUCK

HOUR = timedelta(hours=1)
SECONDS_PER_HOUR = 3600
STAT_DIGITS = 3  # matches NUMERIC(7, 3) of the aggregate columns


def floor_hour(moment: datetime) -> datetime:
    """Start of the hour that contains ``moment``."""
    return moment.replace(minute=0, second=0, microsecond=0)


def reading_value(reading: Measurement, field: str) -> float | None:
    """Numeric value of one sensor in a reading (booleans become 0 or 1)."""
    value = getattr(reading, field)
    return None if value is None else float(value)


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, STAT_DIGITS)


def _aggregate_row(
    node_id: uuid.UUID, metric: Metric, hour: datetime, stats: Description
) -> dict[str, Any]:
    return {
        "node_id": node_id,
        "metric": metric,
        "hour_start": hour,
        "sample_count": stats.count,
        "min_value": _rounded(stats.minimum),
        "max_value": _rounded(stats.maximum),
        "mean_value": _rounded(stats.mean),
        "median_value": _rounded(stats.median),
        "std_value": _rounded(stats.std),
        "completeness": _rounded(stats.completeness),
    }


def hourly_rows(
    node: SensorNode, readings: Sequence[Measurement], first_hour: datetime, end_hour: datetime
) -> list[dict[str, Any]]:
    """Aggregate rows for every hour in [first_hour, end_hour) and every metric.

    Hours without readings are kept with n = 0 and C = 0: a gap in the data is
    information too (rule R-09 detects a silent node by it).
    """
    expected = max(1, SECONDS_PER_HOUR // node.measurement_interval_s)
    by_hour: dict[datetime, list[Measurement]] = defaultdict(list)
    for reading in readings:
        by_hour[floor_hour(reading.measured_at)].append(reading)

    rows = []
    hour = first_hour
    while hour < end_hour:
        hour_readings = by_hour.get(hour, [])
        for metric, field in METRIC_FIELDS.items():
            values = [
                value
                for reading in hour_readings
                if (value := reading_value(reading, field)) is not None
            ]
            rows.append(_aggregate_row(node.id, metric, hour, describe(values, expected)))
        hour += HOUR
    return rows


class AggregationService:
    """Recalculates hourly aggregates; safe to run repeatedly over the same period."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.aggregates = AggregateRepository(db)
        self.readings = ReadingWindowRepository(db)
        self.nodes = NodeRepository(db)

    def aggregate_farm(self, farm_id: uuid.UUID, start: datetime, end: datetime) -> int:
        """Aggregate all working nodes of a farm for complete hours in [start, end).

        Returns the number of aggregate rows written.
        """
        nodes = self.nodes.list(
            SensorNode.farm_id == farm_id, SensorNode.status != NodeStatus.RETIRED
        )
        written = sum(self.aggregate_node(node, start, end) for node in nodes)
        self.db.commit()
        return written

    def aggregate_node(self, node: SensorNode, start: datetime, end: datetime) -> int:
        """Aggregate one node without committing (the caller owns the transaction).

        The current hour is excluded because it is not complete yet, and hours
        before the first reading of the node are not reported as gaps.
        """
        first_reading = self.readings.first_measured_at(node.id)
        if first_reading is None:
            return 0
        first_hour = floor_hour(max(start, first_reading))
        end_hour = floor_hour(end)
        if first_hour >= end_hour:
            return 0
        readings = self.readings.reliable_readings(node.id, first_hour, end_hour, UNRELIABLE_FLAGS)
        rows = hourly_rows(node, readings, first_hour, end_hour)
        self.aggregates.upsert(rows)
        return len(rows)
