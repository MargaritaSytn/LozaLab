"""Typed parameters of the detection rules (Vision & Scope, table 2.1).

Rules keep their parameters as JSON, so an agronomist can tune them per plot.
Before evaluation the JSON is validated against these models: a rule with
broken parameters is skipped instead of failing the whole processing run.
"""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.models.enums import Metric

DEFAULT_COMPARED_METRICS = [Metric.SOIL_MOISTURE, Metric.AIR_TEMPERATURE]


class ThresholdParams(BaseModel):
    """R-01 – R-04: the hourly value stays beyond a threshold for some time."""

    threshold: float
    op: Literal["lt", "le", "gt", "ge"]
    min_duration_h: int = Field(default=1, ge=1)
    reference_range: float = Field(gt=0)
    statistic: Literal["mean", "min", "max"] = "mean"
    season: tuple[str, str] | None = Field(
        default=None, description="Active period as MM-DD pairs, e.g. ['04-01', '10-31']"
    )

    def in_season(self, day: date) -> bool:
        if self.season is None:
            return True
        first, last = self.season
        return first <= day.strftime("%m-%d") <= last


class LeafWetnessParams(BaseModel):
    """R-05: long leaf wetness at moderate temperature and high humidity."""

    min_wet_hours: int = Field(default=6, ge=1)
    t_min: float = 10
    t_max: float = 25
    rh_min: float = 90
    reference_range: float = Field(default=6, gt=0)


class SharpChangeParams(BaseModel):
    """R-06: soil moisture changed by at least ``delta_pp`` within ``window_h`` hours."""

    delta_pp: float = Field(default=8, gt=0)
    window_h: int = Field(default=24, ge=2)
    reference_range: float = Field(default=10, gt=0)


class PlotDeviationParams(BaseModel):
    """R-07: |z| against other plots of the farm stays high for some time."""

    z_threshold: float = Field(default=2, gt=0)
    min_duration_h: int = Field(default=3, ge=1)
    metrics: list[Metric] = Field(default_factory=lambda: list(DEFAULT_COMPARED_METRICS))


class SeasonalDeviationParams(BaseModel):
    """R-08: |x − x̄hist| ≥ k·σhist for the same week of previous seasons."""

    sigma_threshold: float = Field(default=2, gt=0)
    min_history_seasons: int = Field(default=1, ge=1)
    metrics: list[Metric] = Field(default_factory=lambda: list(DEFAULT_COMPARED_METRICS))


class NodeFaultParams(BaseModel):
    """R-09: a silent node, frozen readings or physically impossible values."""

    missing_intervals: int = Field(default=3, ge=1)
    stuck_hours: int = Field(default=6, ge=2)


# Parameter model of every rule of the base set: the code decides how a rule is evaluated.
PARAMS_BY_CODE: dict[str, type[BaseModel]] = {
    "R-01": ThresholdParams,
    "R-02": ThresholdParams,
    "R-03": ThresholdParams,
    "R-04": ThresholdParams,
    "R-05": LeafWetnessParams,
    "R-06": SharpChangeParams,
    "R-07": PlotDeviationParams,
    "R-08": SeasonalDeviationParams,
    "R-09": NodeFaultParams,
}


def rule_params_issue(code: str, params: dict[str, Any]) -> str | None:
    """The first invalid field of a rule's parameters, ``"code"`` for an unknown rule, or None."""
    params_model = PARAMS_BY_CODE.get(code)
    if params_model is None:
        return "code"
    try:
        params_model.model_validate(params)
    except ValidationError as error:
        return ".".join(str(part) for part in error.errors()[0]["loc"])
    return None
