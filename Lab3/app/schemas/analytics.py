"""Schemas of aggregated data and derived indicators."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.enums import Metric


class AggregatePoint(BaseModel):
    """Statistics of one hour of a plot (all nodes of the plot combined)."""

    hour_start: datetime
    sample_count: int
    minimum: float | None
    maximum: float | None
    mean: float | None
    completeness: float = Field(description="Share of expected readings received, 0…1")


class PlotAggregates(BaseModel):
    plot_id: uuid.UUID
    metric: Metric
    unit: str
    points: list[AggregatePoint]


class DailyIndicators(BaseModel):
    """Daily values of a plot for a date in the user's time zone."""

    plot_id: uuid.UUID
    date: date
    timezone: str
    temperature_unit: str
    hours_with_data: int
    air_temperature_min: float | None
    air_temperature_max: float | None
    air_temperature_mean: float | None
    air_humidity_mean_pct: float | None
    dew_point_mean: float | None = Field(description="Magnus formula, in temperature_unit")
    vpd_mean_kpa: float | None = Field(description="Vapour pressure deficit")
    vpd_max_kpa: float | None
    leaf_wetness_hours: int = Field(description="Hours with a wet fraction of at least 0.5")
    gdd_day: float | None = Field(description="Growing degree days of the date, base 10 °C")
    gdd_season: float = Field(description="Degree days accumulated since the season start")
    season_start: date


class PlotDeviation(BaseModel):
    plot_id: uuid.UUID
    code: str
    name: str
    mean: float | None
    z_score: float | None = Field(description="(x − μ) / σ; null if the plot has no data")


class FarmComparison(BaseModel):
    """Plots of a farm compared with each other for one hour."""

    farm_id: uuid.UUID
    metric: Metric
    unit: str
    hour_start: datetime
    plots_with_data: int
    comparable: bool = Field(description="At least three plots have data for the hour")
    mean: float | None
    std: float | None
    plots: list[PlotDeviation]


class SeasonWeek(BaseModel):
    season: int
    week_start: date
    mean: float | None
    sample_count: int = Field(description="Hours with data in the week")


class SeasonalHistory(BaseModel):
    """The current week of a plot compared with the same week of previous seasons."""

    plot_id: uuid.UUID
    metric: Metric
    unit: str
    iso_week: int
    current: SeasonWeek
    history: list[SeasonWeek]
    norm_mean: float | None
    norm_std: float | None
    norm_seasons: int
    deviation_sigma: float | None = Field(description="(x − x̄hist) / σhist of the current week")
