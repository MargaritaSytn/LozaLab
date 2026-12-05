"""Farms (vineyard enterprises) and their members."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CHAR, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import FarmRole, db_enum

if TYPE_CHECKING:
    from app.models.plot import Plot
    from app.models.user import User


class Farm(TimestampMixin, Base):
    """A vineyard enterprise; the unit of data isolation between customers."""

    __tablename__ = "farms"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    region: Mapped[str | None] = mapped_column(String(100))
    country_code: Mapped[str] = mapped_column(CHAR(2), default="UA", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Kyiv", nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    members: Mapped[list["FarmMember"]] = relationship(
        back_populates="farm", cascade="all, delete-orphan"
    )
    plots: Mapped[list["Plot"]] = relationship(back_populates="farm", cascade="all, delete-orphan")


class FarmMember(Base):
    """Membership of a user in a farm with a role (many-to-many with payload)."""

    __tablename__ = "farm_members"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[FarmRole] = mapped_column(db_enum(FarmRole, "farm_role"), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    farm: Mapped[Farm] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(back_populates="memberships")
