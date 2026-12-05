"""Endpoints for rules, events, inspection tasks, routes, inspections and photos."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser, DbSession, Page, Storage, set_total
from app.core.config import get_settings
from app.models.enums import EventStatus, TaskStatus
from app.schemas.common import ERROR_RESPONSES, AwareDatetime
from app.schemas.work import (
    EventRead,
    InspectionCreate,
    InspectionRead,
    InspectionUpdate,
    PhotoRead,
    RouteCreate,
    RouteOptimization,
    RouteOptimizeRequest,
    RouteRead,
    RouteUpdate,
    RuleCreate,
    RuleRead,
    RuleUpdate,
    TaskCreate,
    TaskHistoryRead,
    TaskRead,
    TaskStatusChange,
    TaskUpdate,
)
from app.services.inspection_service import InspectionService
from app.services.task_service import RouteService, RuleService, TaskService

router = APIRouter(responses=ERROR_RESPONSES)


# ── Rules and events ─────────────────────────────────────────────────────────
@router.get("/farms/{farm_id}/rules", response_model=list[RuleRead], tags=["rules"])
def list_rules(farm_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[RuleRead]:
    return [RuleRead.model_validate(rule) for rule in RuleService(db).list_rules(user, farm_id)]


@router.post(
    "/farms/{farm_id}/rules",
    response_model=RuleRead,
    status_code=status.HTTP_201_CREATED,
    tags=["rules"],
)
def create_rule(farm_id: uuid.UUID, data: RuleCreate, user: CurrentUser, db: DbSession) -> RuleRead:
    return RuleRead.model_validate(RuleService(db).create_rule(user, farm_id, data))


@router.patch(
    "/rules/{rule_id}",
    response_model=RuleRead,
    tags=["rules"],
    summary="Change thresholds, weight or state",
)
def update_rule(rule_id: uuid.UUID, data: RuleUpdate, user: CurrentUser, db: DbSession) -> RuleRead:
    return RuleRead.model_validate(RuleService(db).update_rule(user, rule_id, data))


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["rules"])
def delete_rule(rule_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    RuleService(db).delete_rule(user, rule_id)


@router.get(
    "/farms/{farm_id}/events",
    response_model=list[EventRead],
    tags=["events"],
    summary="Detected unusual-condition events (newest first)",
)
def list_events(
    farm_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    page: Page,
    response: Response,
    event_status: Annotated[EventStatus | None, Query(alias="status")] = None,
    plot_id: uuid.UUID | None = None,
) -> list[EventRead]:
    items, total = RuleService(db).list_events(
        user, farm_id, event_status, plot_id, page.limit, page.offset
    )
    set_total(response, total)
    return [EventRead.model_validate(event) for event in items]


# ── Inspection tasks ─────────────────────────────────────────────────────────
@router.get(
    "/farms/{farm_id}/inspection-tasks",
    response_model=list[TaskRead],
    tags=["inspection-tasks"],
    summary="Plots that need inspection, ordered by priority",
)
def list_tasks(
    farm_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    page: Page,
    response: Response,
    task_status: Annotated[list[TaskStatus] | None, Query(alias="status")] = None,
    plot_id: uuid.UUID | None = None,
) -> list[TaskRead]:
    items, total = TaskService(db).list_tasks(
        user, farm_id, task_status, plot_id, page.limit, page.offset
    )
    set_total(response, total)
    return [TaskRead.model_validate(task) for task in items]


@router.post(
    "/farms/{farm_id}/inspection-tasks",
    response_model=TaskRead,
    status_code=status.HTTP_201_CREATED,
    tags=["inspection-tasks"],
    summary="Create a manual inspection task",
)
def create_task(farm_id: uuid.UUID, data: TaskCreate, user: CurrentUser, db: DbSession) -> TaskRead:
    return TaskRead.model_validate(TaskService(db).create_task(user, farm_id, data))


@router.get("/inspection-tasks/{task_id}", response_model=TaskRead, tags=["inspection-tasks"])
def get_task(task_id: int, user: CurrentUser, db: DbSession) -> TaskRead:
    return TaskRead.model_validate(TaskService(db).get_task(user, task_id))


@router.patch("/inspection-tasks/{task_id}", response_model=TaskRead, tags=["inspection-tasks"])
def update_task(task_id: int, data: TaskUpdate, user: CurrentUser, db: DbSession) -> TaskRead:
    return TaskRead.model_validate(TaskService(db).update_task(user, task_id, data))


@router.delete(
    "/inspection-tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["inspection-tasks"]
)
def delete_task(task_id: int, user: CurrentUser, db: DbSession) -> None:
    TaskService(db).delete_task(user, task_id)


@router.post(
    "/inspection-tasks/{task_id}/status",
    response_model=TaskRead,
    tags=["inspection-tasks"],
    summary="Change task status; closing requires a result",
)
def change_task_status(
    task_id: int, data: TaskStatusChange, user: CurrentUser, db: DbSession
) -> TaskRead:
    return TaskRead.model_validate(TaskService(db).change_status(user, task_id, data))


@router.get(
    "/inspection-tasks/{task_id}/history",
    response_model=list[TaskHistoryRead],
    tags=["inspection-tasks"],
)
def task_history(task_id: int, user: CurrentUser, db: DbSession) -> list[TaskHistoryRead]:
    return [
        TaskHistoryRead.model_validate(item) for item in TaskService(db).get_history(user, task_id)
    ]


# ── Routes ───────────────────────────────────────────────────────────────────
@router.get("/farms/{farm_id}/routes", response_model=list[RouteRead], tags=["routes"])
def list_routes(
    farm_id: uuid.UUID, user: CurrentUser, db: DbSession, page: Page, response: Response
) -> list[RouteRead]:
    items, total = RouteService(db).list_routes(user, farm_id, page.limit, page.offset)
    set_total(response, total)
    return [RouteRead.model_validate(route) for route in items]


@router.post(
    "/farms/{farm_id}/routes",
    response_model=RouteRead,
    status_code=status.HTTP_201_CREATED,
    tags=["routes"],
)
def create_route(
    farm_id: uuid.UUID, data: RouteCreate, user: CurrentUser, db: DbSession
) -> RouteRead:
    return RouteRead.model_validate(RouteService(db).create_route(user, farm_id, data))


@router.get("/routes/{route_id}", response_model=RouteRead, tags=["routes"])
def get_route(route_id: uuid.UUID, user: CurrentUser, db: DbSession) -> RouteRead:
    return RouteRead.model_validate(RouteService(db).get_route(user, route_id))


@router.patch("/routes/{route_id}", response_model=RouteRead, tags=["routes"])
def update_route(
    route_id: uuid.UUID, data: RouteUpdate, user: CurrentUser, db: DbSession
) -> RouteRead:
    return RouteRead.model_validate(RouteService(db).update_route(user, route_id, data))


@router.post(
    "/routes/{route_id}:optimize",
    response_model=RouteOptimization,
    tags=["routes"],
    summary="Reorder a planned round: critical tasks first, then nearest neighbour with 2-opt",
)
def optimize_route(
    route_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    data: RouteOptimizeRequest | None = None,
) -> RouteOptimization:
    start = data.start if data else None
    route, distance_km, unplaced = RouteService(db).optimize_route(user, route_id, start)
    return RouteOptimization(
        route=RouteRead.model_validate(route), distance_km=distance_km, unplaced_task_ids=unplaced
    )


@router.delete("/routes/{route_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["routes"])
def delete_route(route_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    RouteService(db).delete_route(user, route_id)


# ── Inspections and photos ───────────────────────────────────────────────────
@router.get(
    "/farms/{farm_id}/inspections", response_model=list[InspectionRead], tags=["inspections"]
)
def list_inspections(
    farm_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    page: Page,
    response: Response,
    plot_id: uuid.UUID | None = None,
) -> list[InspectionRead]:
    items, total = InspectionService(db, storage).list_inspections(
        user, farm_id, plot_id, page.limit, page.offset
    )
    set_total(response, total)
    return [InspectionRead.model_validate(item) for item in items]


@router.post(
    "/farms/{farm_id}/inspections",
    response_model=InspectionRead,
    status_code=status.HTTP_201_CREATED,
    tags=["inspections"],
    summary="Save an observation; repeated client_uuid returns the stored record with 200",
)
def create_inspection(
    farm_id: uuid.UUID,
    data: InspectionCreate,
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    response: Response,
) -> InspectionRead:
    inspection, created = InspectionService(db, storage).create_inspection(user, farm_id, data)
    if not created:
        response.status_code = status.HTTP_200_OK
    return InspectionRead.model_validate(inspection)


@router.get("/inspections/{inspection_id}", response_model=InspectionRead, tags=["inspections"])
def get_inspection(
    inspection_id: int, user: CurrentUser, db: DbSession, storage: Storage
) -> InspectionRead:
    return InspectionRead.model_validate(
        InspectionService(db, storage).get_inspection(user, inspection_id)
    )


@router.patch("/inspections/{inspection_id}", response_model=InspectionRead, tags=["inspections"])
def update_inspection(
    inspection_id: int, data: InspectionUpdate, user: CurrentUser, db: DbSession, storage: Storage
) -> InspectionRead:
    return InspectionRead.model_validate(
        InspectionService(db, storage).update_inspection(user, inspection_id, data)
    )


@router.delete(
    "/inspections/{inspection_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["inspections"]
)
def delete_inspection(
    inspection_id: int, user: CurrentUser, db: DbSession, storage: Storage
) -> None:
    InspectionService(db, storage).delete_inspection(user, inspection_id)


@router.post(
    "/inspections/{inspection_id}/photos",
    response_model=PhotoRead,
    status_code=status.HTTP_201_CREATED,
    tags=["photos"],
    summary="Upload a vine photo (JPEG, PNG or WebP)",
)
def upload_photo(
    inspection_id: int,
    user: CurrentUser,
    db: DbSession,
    storage: Storage,
    file: Annotated[UploadFile, File(description="Image file")],
    taken_at: Annotated[AwareDatetime | None, Form()] = None,
) -> PhotoRead:
    # Read one byte more than allowed: an oversized file is detected without loading it whole.
    content = file.file.read(get_settings().max_photo_size_mb * 1024 * 1024 + 1)
    photo = InspectionService(db, storage).add_photo(
        user, inspection_id, content, file.filename, taken_at
    )
    return PhotoRead.model_validate(photo)


@router.get(
    "/photos/{photo_id}", response_class=FileResponse, tags=["photos"], summary="Download a photo"
)
def download_photo(
    photo_id: uuid.UUID, user: CurrentUser, db: DbSession, storage: Storage
) -> FileResponse:
    photo, path = InspectionService(db, storage).get_photo_file(user, photo_id)
    return FileResponse(
        path, media_type=photo.content_type, filename=photo.original_name or path.name
    )


@router.delete("/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["photos"])
def delete_photo(photo_id: uuid.UUID, user: CurrentUser, db: DbSession, storage: Storage) -> None:
    InspectionService(db, storage).delete_photo(user, photo_id)
