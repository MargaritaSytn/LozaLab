"""Export and import of farm data, and the personal data of a user (IR-17, MF-21)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.models.enums import FarmRole, Metric
from app.schemas.admin import AuditEntryRead
from app.schemas.farms import GeoJsonPolygon, PlotAttributes, PlotCreate
from app.schemas.nodes import NodeRead
from app.schemas.users import NotificationRead, UserRead
from app.schemas.work import EventRead, InspectionRead, TaskRead

EXPORT_FORMAT = 1
MAX_IMPORTED_PLOTS = 500
MAX_IMPORTED_RULES = 200


class FarmInfo(BaseModel):
    name: str
    region: str | None
    timezone: str


class RuleData(BaseModel):
    """A rule identified by codes instead of ids, so it can move to another farm."""

    code: str = Field(pattern=r"^R-\d{2}$")
    plot_code: str | None = Field(default=None, description="Set for a plot-specific rule")
    name_uk: str = Field(min_length=2, max_length=150)
    name_en: str = Field(min_length=2, max_length=150)
    metric: Metric | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    weight: int = Field(ge=0, le=100)
    is_enabled: bool = True


def _unique(values: list[Any], what: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{what} must be unique")


class FarmImport(BaseModel):
    """Plots and rules to create or update; other parts of an export are ignored.

    The whole export document can be sent back unchanged: plots are matched
    by code and rules by code and plot code.
    """

    plots: list[PlotCreate] = Field(default_factory=list, max_length=MAX_IMPORTED_PLOTS)
    rules: list[RuleData] = Field(default_factory=list, max_length=MAX_IMPORTED_RULES)

    @field_validator("plots")
    @classmethod
    def distinct_plots(cls, plots: list[PlotCreate]) -> list[PlotCreate]:
        _unique([plot.code for plot in plots], "plot codes")
        return plots

    @field_validator("rules")
    @classmethod
    def distinct_rules(cls, rules: list[RuleData]) -> list[RuleData]:
        _unique([(rule.code, rule.plot_code) for rule in rules], "rule codes per plot")
        return rules


class FarmExport(FarmImport):
    format: int = EXPORT_FORMAT
    exported_at: datetime
    farm: FarmInfo
    nodes: list[NodeRead]
    events: list[EventRead]
    tasks: list[TaskRead]
    inspections: list[InspectionRead]


class ImportResult(BaseModel):
    plots_created: int
    plots_updated: int
    rules_created: int
    rules_updated: int


class PlotFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    geometry: GeoJsonPolygon | None
    properties: PlotAttributes


class PlotFeatureCollection(BaseModel):
    """Plots as GeoJSON (RFC 7946), readable by QGIS and web maps."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[PlotFeature] = Field(max_length=MAX_IMPORTED_PLOTS)

    @field_validator("features")
    @classmethod
    def distinct_plots(cls, features: list[PlotFeature]) -> list[PlotFeature]:
        _unique([feature.properties.code for feature in features], "plot codes")
        return features


class MembershipData(BaseModel):
    farm_id: uuid.UUID
    farm_name: str
    role: FarmRole


class PersonalDataExport(BaseModel):
    """Everything the system keeps about one person (the right of access)."""

    exported_at: datetime
    profile: UserRead
    memberships: list[MembershipData]
    inspections: list[InspectionRead]
    assigned_tasks: list[TaskRead]
    notifications: list[NotificationRead]
    audit: list[AuditEntryRead]


class AccountDeletion(BaseModel):
    password: str = Field(min_length=1, max_length=128)
