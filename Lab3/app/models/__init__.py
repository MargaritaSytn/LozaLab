"""ORM models. Importing this package registers all tables in ``Base.metadata``."""

from app.models.audit import AuditLog
from app.models.farm import Farm, FarmMember
from app.models.inspection import Inspection, Photo
from app.models.measurement import HourlyAggregate, Measurement
from app.models.node import SensorNode
from app.models.notification import Notification
from app.models.plot import Plot
from app.models.route import InspectionRoute, RouteStop
from app.models.rule import ConditionEvent, Rule
from app.models.settings import SystemSetting
from app.models.summary import Summary
from app.models.task import InspectionTask, TaskStatusHistory, task_events
from app.models.user import RefreshToken, User

__all__ = [
    "AuditLog",
    "ConditionEvent",
    "Farm",
    "FarmMember",
    "HourlyAggregate",
    "Inspection",
    "InspectionRoute",
    "InspectionTask",
    "Measurement",
    "Notification",
    "Photo",
    "Plot",
    "RefreshToken",
    "RouteStop",
    "Rule",
    "SensorNode",
    "Summary",
    "SystemSetting",
    "TaskStatusHistory",
    "User",
    "task_events",
]
