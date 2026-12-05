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
