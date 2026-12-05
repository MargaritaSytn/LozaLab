"""Rules for detecting unusual conditions and the events they produce."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    SmallInteger,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, TimestampMixin
from app.models.enums import EventStatus, Metric, db_enum


class Rule(TimestampMixin, Base):
    """A configurable detection rule (R-01 … R-09) of a farm, optionally per plot."""

    __tablename__ = "rules"
    __table_args__ = (CheckConstraint("weight BETWEEN 0 AND 100", name="weight_range"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"), index=True
    )
    plot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plots.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    name_uk: Mapped[str] = mapped_column(String(150), nullable=False)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    metric: Mapped[Metric | None] = mapped_column(db_enum(Metric, "rule_metric"))
    params: Mapped[dict[str, Any]] = mapped_column(nullable=False, default=dict)
    weight: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ConditionEvent(CreatedAtMixin, Base):
    """A detected period of unusual conditions on a plot (shown to users as E-<id>)."""

    __tablename__ = "condition_events"
    __table_args__ = (
        CheckConstraint("severity BETWEEN 0.5 AND 1", name="severity_range"),
        Index("ix_condition_events_plot_status", "plot_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"), index=True
    )
    plot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plots.id", ondelete="CASCADE"))
    node_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sensor_nodes.id", ondelete="SET NULL")
    )
    rule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rules.id", ondelete="SET NULL"))
    started_at: Mapped[datetime] = mapped_column(nullable=False)
    ended_at: Mapped[datetime | None]
    severity: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    status: Mapped[EventStatus] = mapped_column(
        db_enum(EventStatus, "event_status"), default=EventStatus.ACTIVE, nullable=False
    )
    details: Mapped[dict[str, Any] | None]
