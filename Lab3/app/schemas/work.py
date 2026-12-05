"""Schemas for rules, events, inspection tasks, inspections, photos and routes."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Self

from pydantic import BaseModel, Field, computed_field, model_validator

from app.models.enums import (
    EventStatus,
    Metric,
    RouteStatus,
    SummaryStatus,
    TaskPriority,
    TaskResult,
    TaskSource,
    TaskStatus,
)
from app.schemas.common import AwareDatetime, ORMModel


# ── Rules and events ─────────────────────────────────────────────────────────
class RuleCreate(BaseModel):
    code: str = Field(pattern=r"^R-\d{2}$")
    name_uk: str = Field(min_length=2, max_length=150)
    name_en: str = Field(min_length=2, max_length=150)
    metric: Metric | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    weight: int = Field(ge=0, le=100)
    plot_id: uuid.UUID | None = None
    is_enabled: bool = True


class RuleUpdate(BaseModel):
    name_uk: str | None = Field(default=None, min_length=2, max_length=150)
    name_en: str | None = Field(default=None, min_length=2, max_length=150)
    params: dict[str, Any] | None = None
    weight: int | None = Field(default=None, ge=0, le=100)
    is_enabled: bool | None = None


class RuleRead(ORMModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    plot_id: uuid.UUID | None
    code: str
    name_uk: str
    name_en: str
    metric: Metric | None
    params: dict[str, Any]
    weight: int
    is_enabled: bool


class EventRead(ORMModel):
    id: int
    farm_id: uuid.UUID
    plot_id: uuid.UUID
    node_id: uuid.UUID | None
    rule_id: uuid.UUID | None
    started_at: datetime
    ended_at: datetime | None
    severity: Decimal
    status: EventStatus
    details: dict[str, Any] | None

    @computed_field
    @property
    def ref(self) -> str:
        """Human-readable reference used in summaries, e.g. ``E-1024``."""
        return f"E-{self.id}"


# ── Inspection tasks ─────────────────────────────────────────────────────────
class TaskCreate(BaseModel):
    plot_id: uuid.UUID
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    priority_level: TaskPriority = TaskPriority.MEDIUM
    due_at: AwareDatetime | None = None
    assignee_id: uuid.UUID | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    priority_level: TaskPriority | None = None
    due_at: AwareDatetime | None = None
    assignee_id: uuid.UUID | None = None


class TaskStatusChange(BaseModel):
    to_status: TaskStatus
    comment: str | None = Field(default=None, max_length=2000)
    result: TaskResult | None = None
    result_comment: str | None = Field(default=None, max_length=4000)


class TaskRead(ORMModel):
    id: int
    farm_id: uuid.UUID
    plot_id: uuid.UUID
    title: str
    description: str | None
    status: TaskStatus
    priority_level: TaskPriority
    priority_score: Decimal
    priority_breakdown: dict[str, Any] | None
    source: TaskSource
    due_at: datetime | None
    assignee_id: uuid.UUID | None
    result: TaskResult | None
    result_comment: str | None
    created_by: uuid.UUID | None
    closed_by: uuid.UUID | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def ref(self) -> str:
        return f"T-{self.id}"


class TaskHistoryRead(ORMModel):
    from_status: TaskStatus | None
    to_status: TaskStatus
    changed_by: uuid.UUID | None
    changed_at: datetime
    comment: str | None


# ── Inspections and photos ───────────────────────────────────────────────────
class InspectionCreate(BaseModel):
    client_uuid: uuid.UUID = Field(
        description="Generated on the phone; makes offline sync idempotent"
    )
    plot_id: uuid.UUID
    node_id: uuid.UUID | None = None
    task_id: int | None = None
    observed_at: AwareDatetime
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    gps_accuracy_m: Decimal | None = Field(default=None, ge=0, le=10000)
    phenological_stage: str | None = Field(default=None, max_length=50)
    notes: str | None = Field(default=None, max_length=4000)


class InspectionUpdate(BaseModel):
    phenological_stage: str | None = Field(default=None, max_length=50)
    notes: str | None = Field(default=None, max_length=4000)
    task_id: int | None = None


class PhotoRead(ORMModel):
    id: uuid.UUID
    inspection_id: int
    original_name: str | None
    content_type: str
    size_bytes: int
    sha256: str
    taken_at: datetime | None
    created_at: datetime


class InspectionRead(ORMModel):
    id: int
    client_uuid: uuid.UUID
    farm_id: uuid.UUID
    plot_id: uuid.UUID
    node_id: uuid.UUID | None
    task_id: int | None
    author_id: uuid.UUID | None
    observed_at: datetime
    latitude: Decimal | None
    longitude: Decimal | None
    gps_accuracy_m: Decimal | None
    phenological_stage: str | None
    notes: str | None
    synced_at: datetime
    photos: list[PhotoRead] = []

    @computed_field
    @property
    def ref(self) -> str:
        return f"I-{self.id}"


# ── Routes ───────────────────────────────────────────────────────────────────
class RouteCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    planned_date: date
    assignee_id: uuid.UUID | None = None
    task_ids: list[int] = Field(min_length=1, max_length=100, description="Tasks in visiting order")


class RouteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    planned_date: date | None = None
    assignee_id: uuid.UUID | None = None
    status: RouteStatus | None = None
    task_ids: list[int] | None = Field(default=None, min_length=1, max_length=100)


class RouteOptimizeRequest(BaseModel):
    """Optional start of the round, e.g. the farm office; by default the most urgent plot."""

    start_latitude: float | None = Field(default=None, ge=-90, le=90)
    start_longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_both_or_none(self) -> Self:
        if (self.start_latitude is None) != (self.start_longitude is None):
            raise ValueError("start_latitude and start_longitude go together")
        return self

    @property
    def start(self) -> tuple[float, float] | None:
        if self.start_latitude is None or self.start_longitude is None:
            return None
        return self.start_latitude, self.start_longitude


class RouteStopRead(ORMModel):
    task_id: int
    stop_order: int


class RouteRead(ORMModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    name: str
    planned_date: date
    assignee_id: uuid.UUID | None
    status: RouteStatus
    created_by: uuid.UUID | None
    created_at: datetime
    stops: list[RouteStopRead]


class RouteOptimization(BaseModel):
    route: RouteRead
    distance_km: float = Field(description="Length of the round between plot centres")
    unplaced_task_ids: list[int] = Field(
        description="Tasks of plots without a contour; they stay at the end of the round"
    )


# ── Condition summaries ──────────────────────────────────────────────────────
class SummaryRequest(BaseModel):
    plot_id: uuid.UUID | None = Field(default=None, description="Only this plot; default: all")
    period_start: AwareDatetime | None = Field(default=None, description="Default: 24 h ago")
    period_end: AwareDatetime | None = Field(default=None, description="Default: now")


class SummaryRead(ORMModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    plot_id: uuid.UUID | None
    period_start: datetime
    period_end: datetime
    locale: str
    status: SummaryStatus
    content: dict[str, Any] | None = Field(
        description='{"items": [{"text", "refs"}], "draft_tasks": [{"ref", "plot", "refs"}]}'
    )
    model_name: str | None
    prompt_version: str | None
    requested_by: uuid.UUID | None
    created_at: datetime
