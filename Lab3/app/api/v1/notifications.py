"""In-app notifications of the current user."""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentUser, DbSession, Page, RequestLocale, set_total
from app.schemas.common import ERROR_RESPONSES
from app.schemas.users import NotificationRead
from app.services.notification_service import NotificationService, to_read

router = APIRouter(responses=ERROR_RESPONSES, tags=["notifications"])


@router.get(
    "/users/me/notifications",
    response_model=list[NotificationRead],
    summary="Notifications of the current user in the request language (newest first)",
)
def list_notifications(
    user: CurrentUser,
    db: DbSession,
    locale: RequestLocale,
    page: Page,
    response: Response,
    unread_only: Annotated[bool, Query()] = False,
) -> list[NotificationRead]:
    items, total = NotificationService(db).list_mine(user, unread_only, page.limit, page.offset)
    set_total(response, total)
    return [to_read(item, locale) for item in items]


@router.post(
    "/notifications/{notification_id}/read",
    response_model=NotificationRead,
    summary="Mark a notification as read",
)
def mark_notification_read(
    notification_id: int, user: CurrentUser, db: DbSession, locale: RequestLocale
) -> NotificationRead:
    return to_read(NotificationService(db).mark_read(user, notification_id), locale)
