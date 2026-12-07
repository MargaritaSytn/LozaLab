"""Administration of the system (available to system administrators only)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import FileResponse

from app.api.deps import AdminUser, DbSession, Page, RequestLocale, Storage, set_total
from app.core.security import utc_now
from app.models.enums import AuditAction
from app.schemas.admin import (
    AdminFarmRead,
    AdminUserRead,
    AdminUserUpdate,
    AuditEntryRead,
    BackupRead,
    FarmProcessingRead,
    NodeKeyRead,
    RestoreRead,
    SystemSettingsRead,
    SystemSettingsValues,
    SystemStats,
    UserSort,
)
from app.schemas.common import ERROR_RESPONSES, AwareDatetime
from app.services.admin_service import AdminService, UserFilter
from app.services.audit_service import AuditService
from app.services.backup_service import BackupInfo, BackupService
from app.services.settings_service import SettingsService

router = APIRouter(prefix="/admin", responses=ERROR_RESPONSES, tags=["admin"])


@router.get(
    "/users",
    response_model=list[AdminUserRead],
    summary="Users of the system with search, filters and sorting",
)
def list_users(
    _admin: AdminUser,
    db: DbSession,
    locale: RequestLocale,
    page: Page,
    response: Response,
    search: Annotated[
        str | None, Query(max_length=100, description="Part of e-mail or name")
    ] = None,
    is_active: bool | None = None,
    is_system_admin: bool | None = None,
    sort: UserSort = UserSort.CREATED_AT,
    descending: bool = False,
) -> list[AdminUserRead]:
    filters = UserFilter(search=search, is_active=is_active, is_system_admin=is_system_admin)
    items, total = AdminService(db).list_users(
        filters, sort, descending, locale, (page.limit, page.offset)
    )
    set_total(response, total)
    return [AdminUserRead.model_validate(user) for user in items]


@router.patch(
    "/users/{user_id}",
    response_model=AdminUserRead,
    summary="Block or unblock a user, grant or revoke administrator rights",
)
def update_user(
    user_id: uuid.UUID, data: AdminUserUpdate, admin: AdminUser, db: DbSession
) -> AdminUserRead:
    return AdminUserRead.model_validate(AdminService(db).update_user(admin, user_id, data))


@router.get(
    "/farms",
    response_model=list[AdminFarmRead],
    summary="All farms with the number of members, plots and nodes",
)
def list_farms(_admin: AdminUser, db: DbSession, page: Page) -> list[AdminFarmRead]:
    return AdminService(db).list_farms(page.limit, page.offset)


@router.get("/stats", response_model=SystemStats, summary="Current state of the system")
def system_stats(_admin: AdminUser, db: DbSession) -> SystemStats:
    return AdminService(db).system_stats()


@router.get(
    "/audit-log",
    response_model=list[AuditEntryRead],
    summary="Security-relevant actions, newest first",
)
def audit_log(
    _admin: AdminUser,
    db: DbSession,
    page: Page,
    response: Response,
    action: AuditAction | None = None,
    user_id: uuid.UUID | None = None,
    entity_type: Annotated[str | None, Query(max_length=50)] = None,
    time_from: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    time_to: Annotated[AwareDatetime | None, Query(alias="to")] = None,
) -> list[AuditEntryRead]:
    items, total = AuditService(db).list_entries(
        action, user_id, entity_type, (time_from, time_to), (page.limit, page.offset)
    )
    set_total(response, total)
    return [AuditEntryRead.model_validate(entry) for entry in items]


@router.get(
    "/node-keys",
    response_model=list[NodeKeyRead],
    summary="Age of device keys of all nodes, oldest first",
)
def node_keys(_admin: AdminUser, db: DbSession, only_due: bool = False) -> list[NodeKeyRead]:
    return AdminService(db).node_key_report(utc_now(), only_due)


@router.post(
    "/processing:run",
    response_model=list[FarmProcessingRead],
    summary="Run aggregation, rules and task planning for all farms now",
)
def run_processing(admin: AdminUser, db: DbSession) -> list[FarmProcessingRead]:
    reports = AdminService(db).run_processing(admin)
    return [FarmProcessingRead(**report.as_dict()) for report in reports]


@router.get("/settings", response_model=SystemSettingsRead, summary="Current system settings")
def read_settings(_admin: AdminUser, db: DbSession) -> SystemSettingsRead:
    return SettingsService(db).read()


@router.put(
    "/settings",
    response_model=SystemSettingsRead,
    summary="Replace the system settings; they apply without a restart",
)
def replace_settings(
    data: SystemSettingsValues, admin: AdminUser, db: DbSession
) -> SystemSettingsRead:
    return SettingsService(db).replace(admin, data)


def _backup_read(info: BackupInfo) -> BackupRead:
    return BackupRead(name=info.name, created_at=info.created_at, size_bytes=info.size_bytes)


@router.post(
    "/backups",
    response_model=BackupRead,
    status_code=status.HTTP_201_CREATED,
    summary="Back up all data and photos now",
)
def create_backup(admin: AdminUser, db: DbSession, storage: Storage) -> BackupRead:
    return _backup_read(BackupService(db, storage).create(admin.id))


@router.get("/backups", response_model=list[BackupRead], summary="Stored backups, newest first")
def list_backups(_admin: AdminUser, db: DbSession, storage: Storage) -> list[BackupRead]:
    return [_backup_read(info) for info in BackupService(db, storage).list_backups()]


@router.get(
    "/backups/{name}",
    response_class=FileResponse,
    summary="Download a backup archive",
    responses={200: {"content": {"application/zip": {}}}},
)
def download_backup(name: str, _admin: AdminUser, db: DbSession, storage: Storage) -> FileResponse:
    path = BackupService(db, storage).path_of(name)
    return FileResponse(path, media_type="application/zip", filename=name)


@router.post(
    "/backups/{name}:restore",
    response_model=RestoreRead,
    summary="Replace all data with a backup; the current state is backed up first",
)
def restore_backup(name: str, admin: AdminUser, db: DbSession, storage: Storage) -> RestoreRead:
    report = BackupService(db, storage).restore(admin, name)
    return RestoreRead(
        name=report.name,
        tables=report.tables,
        photos=report.photos,
        safety_backup=report.safety_backup,
    )
