"""Schemas of the administration API."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import Locale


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
