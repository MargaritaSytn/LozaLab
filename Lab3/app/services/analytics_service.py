"""Read side of the analytics: hourly series and daily indicators of a plot (BL-1, BL-2)."""

import statistics
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import utc_now
from app.core.units import temperature_delta_for, temperature_for, temperature_unit
from app.models import User
from app.models.enums import FarmRole, Metric, UnitSystem
from app.repositories.analytics import AggregateRepository, PlotHour
from app.schemas.analytics import AggregatePoint, DailyIndicators, PlotAggregates
from app.services.access import AccessService
from app.services.agro_metrics import (
    degree_days,
    dew_point_c,
    growing_degree_days,
    leaf_wetness_hours,
    season_start,
    vapour_pressure_deficit_kpa,
)

DEFAULT_PERIOD = timedelta(hours=24)
MAX_PERIOD_DAYS = 31  # one month of hourly points is enough for a chart
OUTPUT_DIGITS = 2
NON_TEMPERATURE_UNITS = {
    Metric.SOIL_MOISTURE: "%",
    Metric.AIR_HUMIDITY: "%",
    Metric.LEAF_WETNESS: "fraction",
}

ValueConverter = Callable[[float | None], float | None]


def resolve_period(
    time_from: datetime | None, time_to: datetime | None
) -> tuple[datetime, datetime]:
    """Default to the last 24 hours and reject empty or too long periods."""
    end = time_to or utc_now()
    start = time_from or end - DEFAULT_PERIOD
    if start >= end or end - start > timedelta(days=MAX_PERIOD_DAYS):
        raise AppError("period_invalid", status_code=422, max_days=MAX_PERIOD_DAYS)
    return start, end


def local_midnight(day: date, zone: ZoneInfo) -> datetime:
    """UTC instant of the start of ``day`` in the given time zone."""
    return datetime(day.year, day.month, day.day, tzinfo=zone).astimezone(UTC)


def daily_extremes(hours: Sequence[PlotHour], zone: ZoneInfo) -> dict[date, tuple[float, float]]:
    """Minimum and maximum temperature of every local day that has data."""
    extremes: dict[date, tuple[float, float]] = {}
    for hour in hours:
        if hour.minimum is None or hour.maximum is None:
            continue
        day = hour.hour_start.astimezone(zone).date()
        low, high = extremes.get(day, (hour.minimum, hour.maximum))
        extremes[day] = (min(low, hour.minimum), max(high, hour.maximum))
    return extremes


def _mean(values: Sequence[float]) -> float | None:
    return statistics.fmean(values) if values else None


@dataclass(frozen=True)
class DayClimate:
    """Daily indicators of a plot in metric units (°C, %, kPa, hours, °C·day)."""

    hours_with_data: int
    t_min: float | None
    t_max: float | None
    t_mean: float | None
    rh_mean: float | None
    dew_point_mean: float | None
    vpd_mean: float | None
    vpd_max: float | None
    leaf_wetness_hours: int
    gdd_day: float | None
    gdd_season: float


def temperature_humidity_pairs(
    temperature: Sequence[PlotHour], humidity: Sequence[PlotHour]
) -> list[tuple[float, float]]:
    """Hourly (T, RH) means for the hours where both sensors gave data."""
    humidity_by_hour = {hour.hour_start: hour.mean for hour in humidity}
    pairs = []
    for hour in temperature:
        rh = humidity_by_hour.get(hour.hour_start)
        if hour.mean is not None and rh is not None:
            pairs.append((hour.mean, rh))
    return pairs


def day_climate(
    day: date,
    zone: ZoneInfo,
    season_temperature: Sequence[PlotHour],
    humidity: Sequence[PlotHour],
    wetness: Sequence[PlotHour],
) -> DayClimate:
    """Combine hourly plot series into the indicators of one local day.

    Dew point and VPD are calculated for every hour and then averaged,
    because both depend on temperature non-linearly: the value at the mean
    temperature would differ from the mean of hourly values.
    """
    day_start = local_midnight(day, zone)
    temperature = [hour for hour in season_temperature if hour.hour_start >= day_start]
    extremes = daily_extremes(season_temperature, zone)
    today = extremes.get(day)
    pairs = temperature_humidity_pairs(temperature, humidity)
    deficits = [vapour_pressure_deficit_kpa(t, rh) for t, rh in pairs]
    return DayClimate(
        hours_with_data=sum(1 for hour in temperature if hour.sample_count > 0),
        t_min=today[0] if today else None,
        t_max=today[1] if today else None,
        t_mean=_mean([hour.mean for hour in temperature if hour.mean is not None]),
        rh_mean=_mean([hour.mean for hour in humidity if hour.mean is not None]),
        # ln(RH) is undefined at 0 %, so such hours have no dew point.
        dew_point_mean=_mean([dew_point_c(t, rh) for t, rh in pairs if rh > 0]),
        vpd_mean=_mean(deficits),
        vpd_max=max(deficits, default=None),
        leaf_wetness_hours=leaf_wetness_hours(
            hour.mean for hour in wetness if hour.mean is not None
        ),
        gdd_day=degree_days(*today) if today else None,
        gdd_season=growing_degree_days(extremes.values()),
    )


def round_output(value: float | None) -> float | None:
    return None if value is None else round(value, OUTPUT_DIGITS)


def value_converter(metric: Metric, unit_system: UnitSystem) -> ValueConverter:
    """Convert a metric value (a reading, mean or extreme) to the user's units."""
    if metric == Metric.AIR_TEMPERATURE:
        return lambda value: round_output(temperature_for(value, unit_system))
    return round_output


def spread_converter(metric: Metric, unit_system: UnitSystem) -> ValueConverter:
    """Convert a difference of values (σ, deviation), which has no 32 °F offset."""
    if metric == Metric.AIR_TEMPERATURE:
        return lambda value: round_output(temperature_delta_for(value, unit_system))
    return round_output


def metric_unit(metric: Metric, unit_system: UnitSystem) -> str:
    if metric == Metric.AIR_TEMPERATURE:
        return temperature_unit(unit_system)
    return NON_TEMPERATURE_UNITS[metric]


class AnalyticsService:
    def __init__(self, db: Session) -> None:
        self.aggregates = AggregateRepository(db)
        self.access = AccessService(db)

    def plot_aggregates(
        self,
        user: User,
        plot_id: uuid.UUID,
        metric: Metric,
        time_from: datetime | None,
        time_to: datetime | None,
    ) -> PlotAggregates:
        """Hourly series of one metric of a plot in the user's unit system."""
        plot = self.access.require_plot(user, plot_id, FarmRole.VIEWER)
        start, end = resolve_period(time_from, time_to)
        convert = value_converter(metric, user.unit_system)
        points = [
            AggregatePoint(
                hour_start=hour.hour_start,
                sample_count=hour.sample_count,
                minimum=convert(hour.minimum),
                maximum=convert(hour.maximum),
                mean=convert(hour.mean),
                completeness=round(hour.completeness, 3),
            )
            for hour in self.aggregates.plot_hourly(plot.id, metric, start, end)
        ]
        return PlotAggregates(
            plot_id=plot.id,
            metric=metric,
            unit=metric_unit(metric, user.unit_system),
            points=points,
        )

    def plot_indicators(self, user: User, plot_id: uuid.UUID, day: date | None) -> DailyIndicators:
        """Daily temperature, dew point, VPD, LWD and GDD of a plot.

        The day is taken in the user's time zone: a grower in Kyiv expects
        "today" to start at local midnight, not at 00:00 UTC.
        """
        plot = self.access.require_plot(user, plot_id, FarmRole.VIEWER)
        zone = ZoneInfo(user.timezone)
        day = day or utc_now().astimezone(zone).date()
        day_start = local_midnight(day, zone)
        day_end = local_midnight(day + timedelta(days=1), zone)
        first_day = season_start(day)

        climate = day_climate(
            day,
            zone,
            season_temperature=self.aggregates.plot_hourly(
                plot.id, Metric.AIR_TEMPERATURE, local_midnight(first_day, zone), day_end
            ),
            humidity=self.aggregates.plot_hourly(plot.id, Metric.AIR_HUMIDITY, day_start, day_end),
            wetness=self.aggregates.plot_hourly(plot.id, Metric.LEAF_WETNESS, day_start, day_end),
        )
        units = user.unit_system
        temperature = value_converter(Metric.AIR_TEMPERATURE, units)
        degree_sum = spread_converter(Metric.AIR_TEMPERATURE, units)  # GDD is a sum of differences
        return DailyIndicators(
            plot_id=plot.id,
            date=day,
            timezone=user.timezone,
            temperature_unit=temperature_unit(units),
            hours_with_data=climate.hours_with_data,
            air_temperature_min=temperature(climate.t_min),
            air_temperature_max=temperature(climate.t_max),
            air_temperature_mean=temperature(climate.t_mean),
            air_humidity_mean_pct=round_output(climate.rh_mean),
            dew_point_mean=temperature(climate.dew_point_mean),
            vpd_mean_kpa=round_output(climate.vpd_mean),
            vpd_max_kpa=round_output(climate.vpd_max),
            leaf_wetness_hours=climate.leaf_wetness_hours,
            gdd_day=degree_sum(climate.gdd_day),
            gdd_season=degree_sum(climate.gdd_season) or 0.0,
            season_start=first_day,
        )
