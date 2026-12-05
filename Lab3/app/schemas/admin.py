"""Schemas of the administration API."""

import uuid

from pydantic import BaseModel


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
