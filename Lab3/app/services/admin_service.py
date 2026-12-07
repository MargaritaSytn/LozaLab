"""Administration of users and farms, activity monitoring (IR-15, IR-19)."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, or_
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.security import utc_now
from app.models import User
from app.models.enums import AuditAction
from app.repositories.admin import SystemStatsRepository
from app.repositories.entities import NodeRepository, RefreshTokenRepository, UserRepository
from app.schemas.admin import AdminFarmRead, AdminUserUpdate, NodeKeyRead, SystemStats, UserSort
from app.services.audit_service import AuditService
from app.services.farm_service import COLLATIONS
from app.services.processing_service import FarmProcessingReport, ProcessingService
from app.services.settings_service import SettingsService


@dataclass(frozen=True)
class UserFilter:
    search: str | None = None
    is_active: bool | None = None
    is_system_admin: bool | None = None


# Audit actions for every possible change of the two administrative flags.
FLAG_ACTIONS = {
    ("is_active", False): AuditAction.USER_BLOCKED,
    ("is_active", True): AuditAction.USER_UNBLOCKED,
    ("is_system_admin", True): AuditAction.ADMIN_GRANTED,
    ("is_system_admin", False): AuditAction.ADMIN_REVOKED,
}


class AdminService:
    """Callers are checked to be system administrators by the API dependency."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.tokens = RefreshTokenRepository(db)
        self.stats = SystemStatsRepository(db)
        self.nodes = NodeRepository(db)
        self.audit = AuditService(db)

    def list_users(
        self,
        filters: UserFilter,
        sort: UserSort,
        descending: bool,
        locale: str,
        paging: tuple[int, int],
    ) -> tuple[list[User], int]:
        """Users matching the filters; names are sorted by the rules of the request language."""
        conditions = self._conditions(filters)
        columns = {
            UserSort.NAME: User.full_name.collate(COLLATIONS.get(locale, COLLATIONS["en"])),
            UserSort.EMAIL: User.email,
            UserSort.CREATED_AT: User.created_at,
            UserSort.LAST_LOGIN_AT: User.last_login_at,
        }
        column = columns[sort]
        order = column.desc().nulls_last() if descending else column.asc().nulls_last()
        limit, offset = paging
        items = self.users.list(*conditions, order_by=[order, User.id], limit=limit, offset=offset)
        return items, self.users.count(*conditions)

    def update_user(self, admin: User, user_id: uuid.UUID, data: AdminUserUpdate) -> User:
        """Block or unblock an account, grant or revoke administrator rights.

        An administrator cannot change their own flags: otherwise the last
        administrator could lock everybody out of the administration.
        """
        user = self.users.get(user_id)
        if user is None:
            raise NotFoundError("user")
        if user.id == admin.id:
            raise ConflictError("admin_self_change")
        for field, value in data.model_dump(exclude_none=True).items():
            if getattr(user, field) == value:
                continue
            setattr(user, field, value)
            self.audit.record(FLAG_ACTIONS[(field, value)], admin.id, "user", user.id)
        if not user.is_active:
            # The access token expires in minutes and is checked against is_active
            # on every request; revoking refresh tokens ends the sessions for good.
            self.tokens.revoke_all_for_user(user.id, utc_now())
        self.db.commit()
        return user

    def grant_first_admin(self, email: str) -> User:
        """Make an existing account an administrator from the server console.

        The API lets only administrators grant the rights, so the very first one
        is appointed by someone with access to the server; the entry has no actor.
        """
        user = self.users.get_by_email(email)
        if user is None:
            raise NotFoundError("user")
        if not user.is_system_admin:
            user.is_system_admin = True
            self.audit.record(AuditAction.ADMIN_GRANTED, None, "user", user.id, source="console")
            self.db.commit()
        return user

    def list_farms(self, limit: int, offset: int) -> list[AdminFarmRead]:
        return [
            AdminFarmRead(
                id=farm.id,
                name=farm.name,
                region=farm.region,
                timezone=farm.timezone,
                created_at=farm.created_at,
                members=members,
                plots=plots,
                nodes=nodes,
            )
            for farm, members, plots, nodes in self.stats.farms_with_counts(limit, offset)
        ]

    def system_stats(self) -> SystemStats:
        return SystemStats(**self.stats.snapshot(utc_now()))

    def node_key_report(self, now: datetime, only_due: bool) -> list[NodeKeyRead]:
        """IR-18: device keys older than the limit from the settings should be rotated.

        A key never changes on its own, so the older it is, the longer a leaked
        key could have been used; a revoked key (none) also needs attention.
        """
        max_age = SettingsService(self.db).current().node_key_max_age_days
        report = []
        for node, farm_name in self.nodes.with_farm_names():
            age = (now - node.key_issued_at).days if node.key_issued_at else None
            due = age is None or age >= max_age
            if only_due and not due:
                continue
            report.append(
                NodeKeyRead(
                    node_id=node.id,
                    farm_id=node.farm_id,
                    farm_name=farm_name,
                    serial_number=node.serial_number,
                    key_issued_at=node.key_issued_at,
                    key_age_days=age,
                    rotation_due=due,
                )
            )
        return report

    def run_processing(self, admin: User) -> list[FarmProcessingReport]:
        """Start the processing chain now instead of waiting for the worker."""
        reports = ProcessingService(self.db).run_all(utc_now())
        failed = sum(1 for report in reports if report.failed)
        self.audit.record(AuditAction.PROCESSING_RUN, admin.id, farms=len(reports), failed=failed)
        self.db.commit()
        return reports

    @staticmethod
    def _conditions(filters: UserFilter) -> list[ColumnElement[bool]]:
        conditions: list[ColumnElement[bool]] = []
        if filters.search:
            # "%" and "_" typed by the administrator are literal characters, not wildcards.
            text = filters.search.strip().replace("\\", "\\\\")
            text = text.replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{text}%"
            conditions.append(
                or_(
                    User.email.ilike(pattern, escape="\\"),
                    User.full_name.ilike(pattern, escape="\\"),
                )
            )
        if filters.is_active is not None:
            conditions.append(User.is_active.is_(filters.is_active))
        if filters.is_system_admin is not None:
            conditions.append(User.is_system_admin.is_(filters.is_system_admin))
        return conditions
