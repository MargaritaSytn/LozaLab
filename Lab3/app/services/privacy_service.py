"""Rights of a person over their personal data: access and erasure (MF-21, GDPR art. 15, 17)."""

from sqlalchemy.orm import Session

from app.core.errors import AppError, ConflictError
from app.core.security import generate_secret_token, hash_password, utc_now, verify_password
from app.models import AuditLog, Inspection, InspectionTask, Notification, User
from app.models.enums import AuditAction
from app.repositories.entities import (
    AuditRepository,
    FarmRepository,
    InspectionRepository,
    MemberRepository,
    NotificationRepository,
    RefreshTokenRepository,
    TaskRepository,
    UserRepository,
)
from app.schemas.admin import AuditEntryRead
from app.schemas.exchange import MembershipData, PersonalDataExport
from app.schemas.users import UserRead
from app.schemas.work import InspectionRead, TaskRead
from app.services.audit_service import AuditService
from app.services.notification_service import to_read

DELETED_NAME = "Deleted user"
# The .invalid top-level domain is reserved (RFC 2606), so it is never a real mailbox.
DELETED_EMAIL_DOMAIN = "deleted.invalid"


class PrivacyService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.tokens = RefreshTokenRepository(db)
        self.farms = FarmRepository(db)
        self.members = MemberRepository(db)
        self.inspections = InspectionRepository(db)
        self.tasks = TaskRepository(db)
        self.notifications = NotificationRepository(db)
        self.audit_entries = AuditRepository(db)
        self.audit = AuditService(db)

    def export_personal_data(self, user: User, locale: str) -> PersonalDataExport:
        """Everything linked to the person, in one machine-readable document."""
        export = PersonalDataExport(
            exported_at=utc_now(),
            profile=UserRead.model_validate(user),
            memberships=[
                MembershipData(farm_id=farm.id, farm_name=farm.name, role=role)
                for farm, role in self.farms.list_for_user(user.id)
            ],
            inspections=[
                InspectionRead.model_validate(item)
                for item in self.inspections.list(
                    Inspection.author_id == user.id, order_by=[Inspection.id]
                )
            ],
            assigned_tasks=[
                TaskRead.model_validate(item)
                for item in self.tasks.list(
                    InspectionTask.assignee_id == user.id, order_by=[InspectionTask.id]
                )
            ],
            notifications=[
                to_read(item, locale)
                for item in self.notifications.list(
                    Notification.user_id == user.id, order_by=[Notification.id]
                )
            ],
            audit=[
                AuditEntryRead.model_validate(item)
                for item in self.audit_entries.list(
                    AuditLog.user_id == user.id, order_by=[AuditLog.id]
                )
            ],
        )
        self.audit.record(AuditAction.PERSONAL_DATA_EXPORTED, user.id, "user", user.id)
        self.db.commit()
        return export

    def delete_account(self, user: User, password: str) -> None:
        """Erase personal data but keep the account row as an anonymous placeholder.

        Tasks, inspections and the audit log of a farm keep pointing to the same
        id, so the farm's history stays consistent ("checked by a deleted user"),
        while nothing in it identifies the person any more.
        """
        if not verify_password(password, user.password_hash):
            raise AppError("wrong_password", status_code=422)
        self._check_not_irreplaceable(user)
        self.members.delete_for_user(user.id)
        self.tokens.delete_for_user(user.id)
        self.notifications.delete_for_user(user.id)
        self.tasks.unassign_open(user.id)
        user.email = f"deleted-{user.id.hex}@{DELETED_EMAIL_DOMAIN}"
        user.full_name = DELETED_NAME
        # Nobody knows this random password, so the account can never be used again.
        user.password_hash = hash_password(generate_secret_token())
        user.is_active = False
        user.is_system_admin = False
        user.consent_given_at = None
        user.last_login_at = None
        self.audit.record(AuditAction.USER_DELETED, user.id, "user", user.id)
        # Cleared after the last entry, so that entry keeps no address either.
        self.audit_entries.forget_addresses(user.id)
        self.db.commit()

    def _check_not_irreplaceable(self, user: User) -> None:
        """A farm must keep an owner and the system an administrator."""
        farms = self.members.farms_with_only_owner(user.id)
        if farms:
            raise ConflictError("account_last_owner", farms=", ".join(farms))
        if (
            user.is_system_admin
            and self.users.count(User.is_system_admin.is_(True), User.is_active.is_(True)) == 1
        ):
            raise ConflictError("last_admin")
