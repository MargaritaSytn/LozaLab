"""Aggregated data and agrometeorological indicators of plots."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.models.enums import Metric
from app.schemas.analytics import (
    DailyIndicators,
    FarmComparison,
    PlotAggregates,
    SeasonalHistory,
)
from app.schemas.common import ERROR_RESPONSES, AwareDatetime
from app.services.analytics_service import AnalyticsService
from app.services.comparison_service import ComparisonService

router = APIRouter(responses=ERROR_RESPONSES, tags=["analytics"])


@router.get(
    "/plots/{plot_id}/aggregates",
    response_model=PlotAggregates,
    summary="Hourly statistics of a plot metric (default: the last 24 hours, at most 31 days)",
)
def get_plot_aggregates(
    plot_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    metric: Metric,
    time_from: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    time_to: Annotated[AwareDatetime | None, Query(alias="to")] = None,
) -> PlotAggregates:
    return AnalyticsService(db).plot_aggregates(user, plot_id, metric, time_from, time_to)


@router.get(
    "/plots/{plot_id}/indicators",
    response_model=DailyIndicators,
    summary="Daily dew point, VPD, leaf wetness duration and growing degree days of a plot",
)
def get_plot_indicators(
    plot_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    day: Annotated[
        date | None, Query(alias="date", description="Local date; default is today")
    ] = None,
) -> DailyIndicators:
    return AnalyticsService(db).plot_indicators(user, plot_id, day)


@router.get(
    "/farms/{farm_id}/comparisons",
    response_model=FarmComparison,
    summary="z-scores of all plots of a farm for one hour (needs data from at least 3 plots)",
)
def get_farm_comparison(
    farm_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    metric: Metric,
    at: Annotated[
        AwareDatetime | None, Query(description="Any moment of the hour; default: last hour")
    ] = None,
) -> FarmComparison:
    return ComparisonService(db).farm_comparison(user, farm_id, metric, at)


@router.get(
    "/plots/{plot_id}/seasons",
    response_model=SeasonalHistory,
    summary="The week of a date compared with the same week of up to five previous seasons",
)
def get_plot_seasons(
    plot_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    metric: Metric,
    day: Annotated[
        date | None, Query(alias="date", description="Local date; default is today")
    ] = None,
) -> SeasonalHistory:
    return ComparisonService(db).seasonal_history(user, plot_id, metric, day)
