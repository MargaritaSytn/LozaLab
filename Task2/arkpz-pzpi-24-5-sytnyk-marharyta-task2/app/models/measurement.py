"""Raw measurements and hourly aggregates."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import MeasurementSource, Metric, db_enum

# Bit flags set by the node firmware for every reading.
QUALITY_OK = 0
QUALITY_OUT_OF_RANGE = 1
QUALITY_SENSOR_ERROR = 2
QUALITY_STUCK = 4


class Measurement(Base):
    """One polling cycle of a node: all sensor values with a common timestamp."""

    __tablename__ = "measurements"
    __table_args__ = (
        UniqueConstraint("node_id", "seq_no"),  # idempotent ingestion of repeated batches
        Index("ix_measurements_node_time", "node_id", "measured_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sensor_nodes.id", ondelete="CASCADE"), nullable=False
    )
    seq_no: Mapped[int] = mapped_column(BigInteger, nullable=False)
    measured_at: Mapped[datetime] = mapped_column(nullable=False)
    received_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    soil_moisture_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    air_temperature_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    air_humidity_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    leaf_wetness_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    battery_v: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    quality_flags: Mapped[int] = mapped_column(SmallInteger, default=QUALITY_OK, nullable=False)
    source: Mapped[MeasurementSource] = mapped_column(
        db_enum(MeasurementSource, "measurement_source"),
        default=MeasurementSource.DIRECT,
        nullable=False,
    )


class HourlyAggregate(Base):
    """Hourly statistics of one metric of one node (filled by the aggregation job)."""

    __tablename__ = "hourly_aggregates"

    node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sensor_nodes.id", ondelete="CASCADE"), primary_key=True
    )
    metric: Mapped[Metric] = mapped_column(db_enum(Metric, "metric"), primary_key=True)
    hour_start: Mapped[datetime] = mapped_column(primary_key=True)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    min_value: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))
    max_value: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))
    mean_value: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))
    median_value: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))
    std_value: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))
    completeness: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
