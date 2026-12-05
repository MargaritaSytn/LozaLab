"""Aggregated data and agrometeorological indicators of plots."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.models.enums import Metric
from app.schemas.analytics import DailyIndicators, PlotAggregates
from app.schemas.common import ERROR_RESPONSES, AwareDatetime
from app.services.analytics_service import AnalyticsService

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
