"""Shared schema helpers."""

from datetime import UTC, datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, ConfigDict


class ORMModel(BaseModel):
    """Base for response models built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None


class ErrorResponse(BaseModel):
    """Format of every error returned by the API."""

    error: ErrorBody


def _check_timezone(value: str) -> str:
    """Accept only IANA time zone identifiers such as ``Europe/Kyiv``."""
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Unknown IANA time zone: {value}") from exc
    return value


def _require_aware(value: datetime) -> datetime:
    """Reject naive datetimes and normalize to UTC."""
    if value.tzinfo is None:
        raise ValueError("Datetime must include a UTC offset, e.g. 2026-05-01T06:00:00Z")
    return value.astimezone(UTC)


TimeZoneName = Annotated[str, AfterValidator(_check_timezone)]
AwareDatetime = Annotated[datetime, AfterValidator(_require_aware)]

ERROR_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Not authenticated"},
    403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    404: {"model": ErrorResponse, "description": "Not found"},
    422: {"model": ErrorResponse, "description": "Validation error"},
}
