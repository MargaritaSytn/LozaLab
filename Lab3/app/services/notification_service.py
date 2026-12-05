"""Reading and acknowledging in-app notifications."""

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.i18n import translate
from app.core.security import utc_now
from app.models import Notification, User
from app.repositories.entities import NotificationRepository
from app.schemas.users import NotificationRead


def to_read(notification: Notification, locale: str) -> NotificationRead:
    return NotificationRead(
        id=notification.id,
        farm_id=notification.farm_id,
        task_id=notification.task_id,
        code=notification.message_code,
        message=translate(notification.message_code, locale, **notification.params),
        created_at=notification.created_at,
        read_at=notification.read_at,
    )


class NotificationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.notifications = NotificationRepository(db)

    def list_mine(
        self, user: User, unread_only: bool, limit: int, offset: int
    ) -> tuple[list[Notification], int]:
        """Notifications of the current user, newest first."""
        conditions = [Notification.user_id == user.id]
        if unread_only:
            conditions.append(Notification.read_at.is_(None))
        items = self.notifications.list(
            *conditions, order_by=[Notification.id.desc()], limit=limit, offset=offset
        )
        return items, self.notifications.count(*conditions)

    def mark_read(self, user: User, notification_id: int) -> Notification:
        """Mark one's own notification as read; someone else's is reported as missing."""
        notification = self.notifications.get(notification_id)
        if notification is None or notification.user_id != user.id:
            raise NotFoundError("notification")
        if notification.read_at is None:
            notification.read_at = utc_now()
            self.db.commit()
        return notification
