"""Schemas of the administration API."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import Locale, Metric, TaskPriority


class FarmProcessingRead(BaseModel):
    """Result of one processing run for one farm."""

    farm_id: uuid.UUID
    aggregate_rows: int
    events_created: int
    events_updated: int
    events_closed: int
    tasks_created: int
    tasks_updated: int
    repeats_suppressed: int
    notifications: int
    skipped_rules: list[str]
    failed: bool


class AdminUserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    locale: Locale
    is_active: bool
    is_system_admin: bool
    created_at: datetime
    last_login_at: datetime | None


class AdminUserUpdate(BaseModel):
    is_active: bool | None = Field(default=None, description="false blocks the account")
    is_system_admin: bool | None = None


class UserSort(StrEnum):
    NAME = "name"
    EMAIL = "email"
    CREATED_AT = "created_at"
    LAST_LOGIN_AT = "last_login_at"


class AdminFarmRead(BaseModel):
    id: uuid.UUID
    name: str
    region: str | None
    timezone: str
    created_at: datetime
    members: int
    plots: int
    nodes: int


class SystemStats(BaseModel):
    users_total: int
    users_active: int
    administrators: int
    farms: int
    plots: int
    nodes_total: int
    nodes_online: int
    measurements_24h: int
    last_measurement_at: datetime | None
    active_events: int
    open_tasks_by_level: dict[str, int]
    summaries_24h: int


class AuditEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: uuid.UUID | None
    action: str
    entity_type: str | None
    entity_id: str | None
    ip_address: str | None
    details: dict[str, Any] | None
    created_at: datetime


class RuleTemplate(BaseModel):
    """A rule copied into every new farm; the farm agronomist tunes the copy."""

    code: str = Field(pattern=r"^R-\d{2}$")
    name_uk: str = Field(min_length=2, max_length=150)
    name_en: str = Field(min_length=2, max_length=150)
    metric: Metric | None = None
    weight: int = Field(ge=0, le=100)
    params: dict[str, Any] = Field(default_factory=dict)
    is_enabled: bool = True


class SystemSettingsValues(BaseModel):
    """Settings an administrator changes without restarting the server (IR-15)."""

    processing_interval_min: int = Field(
        default=15, ge=1, le=1440, description="How often the worker processes all farms"
    )
    # Longer than the longest rule duration (R-02, 24 h), so such a period is fully visible.
    detection_window_h: int = Field(
        default=48, ge=24, le=168, description="How far back the rules are re-evaluated"
    )
    summary_daily_limit: int = Field(
        default=20, ge=1, le=1000, description="Summaries one farm can request per 24 h"
    )
    notification_levels: list[TaskPriority] = Field(
        default=[TaskPriority.CRITICAL, TaskPriority.HIGH],
        description="Task priority levels that notify the owner and agronomists",
    )
    repeat_quiet_period_h: int = Field(
        default=24, ge=0, le=168, description="BL-6: hours after a check without repeated tasks"
    )
    repeat_severity_rise: float = Field(
        default=0.3, ge=0, le=1, description="BL-6: severity rise that still raises a task"
    )
    node_key_max_age_days: int = Field(
        default=180, ge=1, le=3650, description="Older device keys are reported for rotation"
    )
    backup_retention_days: int = Field(
        default=30, ge=1, le=365, description="Older backups are deleted automatically"
    )
    rule_templates: list[RuleTemplate] = Field(min_length=1)

    @field_validator("notification_levels")
    @classmethod
    def distinct_levels(cls, levels: list[TaskPriority]) -> list[TaskPriority]:
        return sorted(set(levels), key=list(TaskPriority).index)

    @field_validator("rule_templates")
    @classmethod
    def distinct_codes(cls, templates: list[RuleTemplate]) -> list[RuleTemplate]:
        codes = [template.code for template in templates]
        if len(codes) != len(set(codes)):
            raise ValueError("rule codes must be unique")
        return templates


class SystemSettingsRead(SystemSettingsValues):
    updated_at: datetime | None
    updated_by: uuid.UUID | None


class BackupRead(BaseModel):
    name: str
    created_at: datetime
    size_bytes: int


class RestoreRead(BaseModel):
    name: str
    tables: dict[str, int] = Field(description="Restored rows per table")
    photos: int
    safety_backup: str = Field(description="Backup of the state just before the restore")


class NodeKeyRead(BaseModel):
    """Age of a node's device key; a missing key means it was revoked."""

    node_id: uuid.UUID
    farm_id: uuid.UUID
    farm_name: str
    serial_number: str
    key_issued_at: datetime | None
    key_age_days: int | None
    rotation_due: bool
