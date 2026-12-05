"""Field inspection tasks, their link to events and status history."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Column,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    Table,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import TaskPriority, TaskResult, TaskSource, TaskStatus, db_enum
from app.models.rule import ConditionEvent

# Many-to-many: one task may be justified by several events of the same plot.
task_events = Table(
    "task_events",
    Base.metadata,
    Column(
        "task_id",
        BigInteger,
        ForeignKey("inspection_tasks.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "event_id",
        BigInteger,
        ForeignKey("condition_events.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class InspectionTask(TimestampMixin, Base):
    """A field check of a plot (shown to users as T-<id>)."""

    __tablename__ = "inspection_tasks"
    __table_args__ = (Index("ix_inspection_tasks_farm_status", "farm_id", "status"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"), nullable=False
    )
    plot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plots.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[TaskStatus] = mapped_column(
        db_enum(TaskStatus, "task_status"), default=TaskStatus.NEW, nullable=False
    )
    priority_level: Mapped[TaskPriority] = mapped_column(
        db_enum(TaskPriority, "task_priority"), default=TaskPriority.MEDIUM, nullable=False
    )
    priority_score: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0"), nullable=False
    )
    # Per-event shares of the priority (BL-5); empty for manual tasks.
    priority_breakdown: Mapped[dict[str, Any] | None]
    source: Mapped[TaskSource] = mapped_column(
        db_enum(TaskSource, "task_source"), default=TaskSource.MANUAL, nullable=False
    )
    due_at: Mapped[datetime | None]
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    result: Mapped[TaskResult | None] = mapped_column(db_enum(TaskResult, "task_result"))
    result_comment: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    closed_at: Mapped[datetime | None]

    events: Mapped[list[ConditionEvent]] = relationship(secondary=task_events)
    history: Mapped[list["TaskStatusHistory"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="TaskStatusHistory.changed_at"
    )


class TaskStatusHistory(Base):
    """Audit trail of task status changes (who, when, from which status, to which)."""

    __tablename__ = "task_status_history"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("inspection_tasks.id", ondelete="CASCADE"), index=True
    )
    from_status: Mapped[TaskStatus | None] = mapped_column(
        db_enum(TaskStatus, "history_from_status")
    )
    to_status: Mapped[TaskStatus] = mapped_column(
        db_enum(TaskStatus, "history_to_status"), nullable=False
    )
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)

    task: Mapped[InspectionTask] = relationship(back_populates="history")
