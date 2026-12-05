"""Plot comparison within a farm and seasonal history of a plot (BL-3)."""

import statistics
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models import Plot, User
from app.models.enums import FarmRole, Metric
from app.repositories.analytics import AggregateRepository
from app.repositories.entities import PlotRepository
from app.schemas.analytics import (
    FarmComparison,
    PlotDeviation,
    SeasonalHistory,
    SeasonWeek,
)
from app.services.access import AccessService
from app.services.aggregation_service import HOUR, floor_hour
from app.services.analytics_service import (
    ValueConverter,
    local_midnight,
    metric_unit,
    round_output,
    spread_converter,
    value_converter,
)
from app.services.plot_comparison import (
    SeasonalNorm,
    Standardized,
    same_week_start,
    seasonal_norm,
    sigma_deviation,
    standardize,
)

HISTORY_SEASONS = 5  # older seasons say little about the current climate
WEEK = timedelta(days=7)


@dataclass(frozen=True)
class WeekValues:
    """Hourly means of one plot in one calendar week of a season."""

    season: int
    week_start: date
    values: list[float]


class ComparisonService:
    def __init__(self, db: Session) -> None:
        self.plots = PlotRepository(db)
        self.aggregates = AggregateRepository(db)
        self.access = AccessService(db)

    def farm_comparison(
        self, user: User, farm_id: uuid.UUID, metric: Metric, at: datetime | None
    ) -> FarmComparison:
        """z-scores of all plots of a farm for one hour (default: the last complete hour)."""
        self.access.require(user, farm_id, FarmRole.VIEWER)
        hour = floor_hour(at or utc_now() - HOUR)
        means = self.aggregates.farm_plot_means(farm_id, metric, hour, hour + HOUR).get(hour, {})
        result = standardize(means)
        value = value_converter(metric, user.unit_system)
        spread = spread_converter(metric, user.unit_system)
        plots = self.plots.list(Plot.farm_id == farm_id, order_by=[Plot.code])
        return FarmComparison(
            farm_id=farm_id,
            metric=metric,
            unit=metric_unit(metric, user.unit_system),
            hour_start=hour,
            plots_with_data=len(means),
            comparable=result is not None,
            mean=value(result.mean) if result else None,
            std=spread(result.std) if result else None,
            plots=[self._deviation(plot, means.get(plot.id), result, value) for plot in plots],
        )

    def hourly_z_scores(
        self, farm_id: uuid.UUID, metric: Metric, start: datetime, end: datetime
    ) -> dict[datetime, Standardized[uuid.UUID]]:
        """Comparison of every hour in [start, end) where at least three plots had data.

        Used by rule R-07; no access check because the processing job calls it.
        """
        hourly = self.aggregates.farm_plot_means(farm_id, metric, start, end)
        return {
            hour: result
            for hour, means in sorted(hourly.items())
            if (result := standardize(means)) is not None
        }

    def seasonal_history(
        self, user: User, plot_id: uuid.UUID, metric: Metric, day: date | None
    ) -> SeasonalHistory:
        """The week of ``day`` in the current season next to the same week of previous seasons."""
        plot = self.access.require_plot(user, plot_id, FarmRole.VIEWER)
        zone = ZoneInfo(user.timezone)
        day = day or utc_now().astimezone(zone).date()
        monday = day - timedelta(days=day.weekday())
        current = self._week_values(plot.id, metric, monday, day.year, zone)
        history = self._history(plot.id, metric, day, zone)
        norm = seasonal_norm({week.season: week.values for week in history})
        current_mean = statistics.fmean(current.values) if current.values else None
        deviation = (
            sigma_deviation(current_mean, norm) if norm and current_mean is not None else None
        )
        value = value_converter(metric, user.unit_system)
        spread = spread_converter(metric, user.unit_system)
        return SeasonalHistory(
            plot_id=plot.id,
            metric=metric,
            unit=metric_unit(metric, user.unit_system),
            iso_week=day.isocalendar().week,
            current=self._season_week(current, value),
            history=[self._season_week(week, value) for week in history],
            norm_mean=value(norm.mean) if norm else None,
            norm_std=spread(norm.std) if norm else None,
            norm_seasons=norm.seasons if norm else 0,
            deviation_sigma=round_output(deviation),
        )

    def seasonal_norm_for(
        self, plot_id: uuid.UUID, metric: Metric, day: date, zone: ZoneInfo
    ) -> SeasonalNorm | None:
        """Seasonal norm of the week of ``day``, used by rule R-08 (no access check)."""
        history = self._history(plot_id, metric, day, zone)
        return seasonal_norm({week.season: week.values for week in history})

    def _history(
        self, plot_id: uuid.UUID, metric: Metric, day: date, zone: ZoneInfo
    ) -> list[WeekValues]:
        """Same week of up to five previous seasons; seasons without data are skipped."""
        weeks = []
        for season in range(day.year - 1, day.year - 1 - HISTORY_SEASONS, -1):
            week_start = same_week_start(day, season)
            if week_start is None:  # that season has no ISO week 53
                continue
            week = self._week_values(plot_id, metric, week_start, season, zone)
            if week.values:
                weeks.append(week)
        return weeks

    def _week_values(
        self, plot_id: uuid.UUID, metric: Metric, week_start: date, season: int, zone: ZoneInfo
    ) -> WeekValues:
        start = local_midnight(week_start, zone)
        hours = self.aggregates.plot_hourly(plot_id, metric, start, start + WEEK)
        values = [hour.mean for hour in hours if hour.mean is not None]
        return WeekValues(season=season, week_start=week_start, values=values)

    @staticmethod
    def _season_week(week: WeekValues, value: ValueConverter) -> SeasonWeek:
        mean = statistics.fmean(week.values) if week.values else None
        return SeasonWeek(
            season=week.season,
            week_start=week.week_start,
            mean=value(mean),
            sample_count=len(week.values),
        )

    @staticmethod
    def _deviation(
        plot: Plot,
        mean: float | None,
        result: Standardized[uuid.UUID] | None,
        value: ValueConverter,
    ) -> PlotDeviation:
        z_score = result.z_scores.get(plot.id) if result else None
        return PlotDeviation(
            plot_id=plot.id,
            code=plot.code,
            name=plot.name,
            mean=value(mean),
            z_score=round_output(z_score),
        )
