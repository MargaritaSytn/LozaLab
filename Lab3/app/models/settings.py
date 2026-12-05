"""System-wide settings changed by administrators at run time."""

import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

SETTINGS_ROW_ID = 1


class SystemSetting(TimestampMixin, Base):
    """The only row of the table holds all settings as one validated JSON document.

    One document instead of a key-value table lets the whole set be checked
    by one schema and replaced in one transaction, so the worker never sees
    a half-updated combination of values.
    """

    __tablename__ = "system_settings"
    __table_args__ = (CheckConstraint(f"id = {SETTINGS_ROW_ID}", name="single_row"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=SETTINGS_ROW_ID)
    values: Mapped[dict[str, Any]] = mapped_column(nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
