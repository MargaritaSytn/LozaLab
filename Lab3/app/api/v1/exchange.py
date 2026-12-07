"""Export and import of farm data; export and erasure of personal data."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession, RequestLocale
from app.schemas.common import ERROR_RESPONSES, AwareDatetime
from app.schemas.exchange import (
    AccountDeletion,
    FarmExport,
    FarmImport,
    ImportResult,
    PersonalDataExport,
    PlotFeatureCollection,
)
from app.services.exchange_service import FarmExchangeService
from app.services.privacy_service import PrivacyService

router = APIRouter(responses=ERROR_RESPONSES)


def _attachment(response: Response, filename: str) -> None:
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'


@router.get(
    "/farms/{farm_id}/export",
    response_model=FarmExport,
    tags=["exchange"],
    summary="The whole farm as one JSON document",
)
def export_farm(
    farm_id: uuid.UUID, user: CurrentUser, db: DbSession, response: Response
) -> FarmExport:
    _attachment(response, f"farm-{farm_id}.json")
    return FarmExchangeService(db).export_farm(user, farm_id)


@router.get(
    "/farms/{farm_id}/export/plots.geojson",
    response_model=PlotFeatureCollection,
    tags=["exchange"],
    summary="Plot contours as a GeoJSON FeatureCollection",
    responses={200: {"content": {"application/geo+json": {}}}},
)
def export_plots(farm_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    collection = FarmExchangeService(db).export_plots(user, farm_id)
    response = Response(collection.model_dump_json(), media_type="application/geo+json")
    _attachment(response, f"plots-{farm_id}.geojson")
    return response


@router.get(
    "/farms/{farm_id}/export/measurements.csv",
    tags=["exchange"],
    summary="Readings of all nodes for a period (UTC, metric units)",
    responses={200: {"content": {"text/csv": {}}}},
)
def export_measurements(
    farm_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    time_from: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    time_to: Annotated[AwareDatetime | None, Query(alias="to")] = None,
) -> Response:
    content = FarmExchangeService(db).export_measurements(user, farm_id, time_from, time_to)
    response = Response(content, media_type="text/csv; charset=utf-8")
    _attachment(response, f"measurements-{farm_id}.csv")
    return response


@router.post(
    "/farms/{farm_id}/import",
    response_model=ImportResult,
    tags=["exchange"],
    summary="Create or update plots and rules from an exported document",
)
def import_farm(
    farm_id: uuid.UUID, data: FarmImport, user: CurrentUser, db: DbSession
) -> ImportResult:
    return FarmExchangeService(db).import_farm(user, farm_id, data)


@router.post(
    "/farms/{farm_id}/import/plots.geojson",
    response_model=ImportResult,
    tags=["exchange"],
    summary="Create or update plots from a GeoJSON FeatureCollection",
)
def import_plots(
    farm_id: uuid.UUID, data: PlotFeatureCollection, user: CurrentUser, db: DbSession
) -> ImportResult:
    return FarmExchangeService(db).import_plots(user, farm_id, data)


@router.get(
    "/users/me/export",
    response_model=PersonalDataExport,
    tags=["users"],
    summary="All personal data of the current user (right of access)",
)
def export_personal_data(
    user: CurrentUser, db: DbSession, locale: RequestLocale, response: Response
) -> PersonalDataExport:
    _attachment(response, "personal-data.json")
    return PrivacyService(db).export_personal_data(user, locale)


@router.delete(
    "/users/me",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["users"],
    summary="Delete the account: personal data are erased, farm records stay anonymous",
)
def delete_account(data: AccountDeletion, user: CurrentUser, db: DbSession) -> None:
    PrivacyService(db).delete_account(user, data.password)
