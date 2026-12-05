"""Audit log of significant user and administrator actions (IR-19)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.request_context import client_ip
from app.models import AuditLog
from app.models.enums import AuditAction
from app.repositories.entities import AuditRepository


class AuditService:
    """Adds entries to the caller's transaction, so an entry exists only if the action succeeded.

    Entries never contain passwords, keys or tokens: only who did what to
    which record, when and from which address.
    """

    def __init__(self, db: Session) -> None:
        self.entries = AuditRepository(db)

    def record(
        self,
        action: AuditAction,
        actor_id: uuid.UUID | None,
        entity_type: str | None = None,
        entity_id: object | None = None,
        **details: Any,
    ) -> None:
        self.entries.add(
            AuditLog(
                user_id=actor_id,
                action=action.value,
                entity_type=entity_type,
                entity_id=None if entity_id is None else str(entity_id),
                ip_address=client_ip.get(),
                details=details or None,
            )
        )

    def list_entries(
        self,
        action: AuditAction | None,
        user_id: uuid.UUID | None,
        entity_type: str | None,
        period: tuple[datetime | None, datetime | None],
        paging: tuple[int, int],
    ) -> tuple[list[AuditLog], int]:
        """Entries matching the filters, newest first."""
        time_from, time_to = period
        conditions = []
        if action is not None:
            conditions.append(AuditLog.action == action.value)
        if user_id is not None:
            conditions.append(AuditLog.user_id == user_id)
        if entity_type is not None:
            conditions.append(AuditLog.entity_type == entity_type)
        if time_from is not None:
            conditions.append(AuditLog.created_at >= time_from)
        if time_to is not None:
            conditions.append(AuditLog.created_at < time_to)
        limit, offset = paging
        items = self.entries.list(
            *conditions, order_by=[AuditLog.id.desc()], limit=limit, offset=offset
        )
        return items, self.entries.count(*conditions)
