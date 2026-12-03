"""Farm, member and plot endpoints."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession, Page, RequestLocale, set_total
from app.core.units import hectares_to_acres
from app.models import Farm, Plot
from app.models.enums import FarmRole
from app.schemas.common import ERROR_RESPONSES
from app.schemas.farms import (
    FarmCreate,
    FarmRead,
    FarmUpdate,
    MemberAdd,
    MemberRead,
    MemberUpdate,
    PlotCreate,
    PlotRead,
    PlotUpdate,
)
from app.services.farm_service import FarmService, PlotService

router = APIRouter(responses=ERROR_RESPONSES)


def _farm_read(farm: Farm, role: FarmRole | None) -> FarmRead:
    result = FarmRead.model_validate(farm)
    result.my_role = role
    return result


def _plot_read(plot: Plot) -> PlotRead:
    result = PlotRead.model_validate(plot)
    result.area_acres = hectares_to_acres(plot.area_ha)
    return result


# ── Farms ────────────────────────────────────────────────────────────────────
@router.get(
    "/farms", response_model=list[FarmRead], tags=["farms"], summary="Farms of the current user"
)
def list_farms(user: CurrentUser, db: DbSession) -> list[FarmRead]:
    return [_farm_read(farm, role) for farm, role in FarmService(db).list_farms(user)]


@router.post(
    "/farms",
    response_model=FarmRead,
    status_code=status.HTTP_201_CREATED,
    tags=["farms"],
    summary="Create a farm; the creator becomes its owner and default rules are added",
)
def create_farm(data: FarmCreate, user: CurrentUser, db: DbSession) -> FarmRead:
    return _farm_read(FarmService(db).create_farm(user, data), FarmRole.OWNER)


@router.get("/farms/{farm_id}", response_model=FarmRead, tags=["farms"])
def get_farm(farm_id: uuid.UUID, user: CurrentUser, db: DbSession) -> FarmRead:
    return _farm_read(*FarmService(db).get_farm(user, farm_id))


@router.patch("/farms/{farm_id}", response_model=FarmRead, tags=["farms"])
def update_farm(farm_id: uuid.UUID, data: FarmUpdate, user: CurrentUser, db: DbSession) -> FarmRead:
    return _farm_read(*FarmService(db).update_farm(user, farm_id, data))


@router.delete(
    "/farms/{farm_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["farms"],
    summary="Delete a farm with all its data (owner only)",
)
def delete_farm(farm_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    FarmService(db).delete_farm(user, farm_id)


# ── Members ──────────────────────────────────────────────────────────────────
@router.get("/farms/{farm_id}/members", response_model=list[MemberRead], tags=["members"])
def list_members(farm_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[MemberRead]:
    return FarmService(db).list_members(user, farm_id)


@router.post(
    "/farms/{farm_id}/members",
    response_model=MemberRead,
    status_code=status.HTTP_201_CREATED,
    tags=["members"],
    summary="Add a registered user to the farm with a role",
)
def add_member(farm_id: uuid.UUID, data: MemberAdd, user: CurrentUser, db: DbSession) -> MemberRead:
    return FarmService(db).add_member(user, farm_id, data)


@router.patch(
    "/farms/{farm_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["members"]
)
def change_member_role(
    farm_id: uuid.UUID, user_id: uuid.UUID, data: MemberUpdate, user: CurrentUser, db: DbSession
) -> None:
    FarmService(db).change_member_role(user, farm_id, user_id, data.role)


@router.delete(
    "/farms/{farm_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["members"]
)
def remove_member(farm_id: uuid.UUID, user_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    FarmService(db).remove_member(user, farm_id, user_id)


# ── Plots ────────────────────────────────────────────────────────────────────
@router.get(
    "/farms/{farm_id}/plots",
    response_model=list[PlotRead],
    tags=["plots"],
    summary="Plots of a farm sorted by name according to the request language",
)
def list_plots(
    farm_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    locale: RequestLocale,
    page: Page,
    response: Response,
) -> list[PlotRead]:
    items, total = PlotService(db).list_plots(user, farm_id, locale, page.limit, page.offset)
    set_total(response, total)
    return [_plot_read(plot) for plot in items]


@router.post(
    "/farms/{farm_id}/plots",
    response_model=PlotRead,
    status_code=status.HTTP_201_CREATED,
    tags=["plots"],
    summary="Create a plot; centroid and area are computed from the GeoJSON contour",
)
def create_plot(farm_id: uuid.UUID, data: PlotCreate, user: CurrentUser, db: DbSession) -> PlotRead:
    return _plot_read(PlotService(db).create_plot(user, farm_id, data))


@router.get("/plots/{plot_id}", response_model=PlotRead, tags=["plots"])
def get_plot(plot_id: uuid.UUID, user: CurrentUser, db: DbSession) -> PlotRead:
    return _plot_read(PlotService(db).get_plot(user, plot_id))


@router.patch("/plots/{plot_id}", response_model=PlotRead, tags=["plots"])
def update_plot(plot_id: uuid.UUID, data: PlotUpdate, user: CurrentUser, db: DbSession) -> PlotRead:
    return _plot_read(PlotService(db).update_plot(user, plot_id, data))


@router.delete("/plots/{plot_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["plots"])
def delete_plot(plot_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    PlotService(db).delete_plot(user, plot_id)
