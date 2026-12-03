"""Enumerations shared by ORM models and API schemas."""

from enum import StrEnum

from sqlalchemy import Enum as SqlEnum


class Locale(StrEnum):
    UK = "uk"
    EN = "en"


class UnitSystem(StrEnum):
    METRIC = "metric"
    IMPERIAL = "imperial"


class FarmRole(StrEnum):
    """Role of a user inside one farm (ordered from weakest to strongest)."""

    VIEWER = "viewer"
    INSPECTOR = "inspector"
    AGRONOMIST = "agronomist"
    OWNER = "owner"

    @property
    def rank(self) -> int:
        return _ROLE_RANK[self]


_ROLE_RANK = {FarmRole.VIEWER: 1, FarmRole.INSPECTOR: 2, FarmRole.AGRONOMIST: 3, FarmRole.OWNER: 4}


class NodeStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    RETIRED = "retired"


class MeasurementSource(StrEnum):
    DIRECT = "direct"  # node -> server over HTTPS
    BLE_RELAY = "ble_relay"  # node -> phone (BLE) -> server


class Metric(StrEnum):
    SOIL_MOISTURE = "soil_moisture"
    AIR_TEMPERATURE = "air_temperature"
    AIR_HUMIDITY = "air_humidity"
    LEAF_WETNESS = "leaf_wetness"


class EventStatus(StrEnum):
    ACTIVE = "active"
    CLOSED = "closed"


class TaskStatus(StrEnum):
    DRAFT = "draft"
    NEW = "new"
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TaskSource(StrEnum):
    RULE = "rule"
    MANUAL = "manual"
    LLM = "llm"


class TaskResult(StrEnum):
    CONFIRMED = "confirmed"
    NOT_CONFIRMED = "not_confirmed"
    NODE_FAULT = "node_fault"
    PLOT_INACCESSIBLE = "plot_inaccessible"


class RouteStatus(StrEnum):
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SummaryStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FALLBACK = "fallback"
    FAILED = "failed"


def db_enum(enum_cls: type[StrEnum], name: str) -> SqlEnum:
    """Store an enum as VARCHAR with a CHECK constraint (portable, easy to migrate)."""
    return SqlEnum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )
