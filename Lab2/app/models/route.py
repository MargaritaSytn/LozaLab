"""Planned field rounds (routes) through plots that need inspection."""

import uuid
from datetime import date

from sqlalchemy import BigInteger, ForeignKey, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import RouteStatus, db_enum


class InspectionRoute(TimestampMixin, Base):
    """An ordered round of inspection tasks assigned to one person for one day."""

    __tablename__ = "inspection_routes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    planned_date: Mapped[date]
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    status: Mapped[RouteStatus] = mapped_column(
        db_enum(RouteStatus, "route_status"), default=RouteStatus.PLANNED, nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    stops: Mapped[list["RouteStop"]] = relationship(
        back_populates="route", cascade="all, delete-orphan", order_by="RouteStop.stop_order"
    )


class RouteStop(Base):
    """A task in a route with its visiting order."""

    __tablename__ = "route_stops"
    __table_args__ = (UniqueConstraint("route_id", "stop_order"),)

    route_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("inspection_routes.id", ondelete="CASCADE"), primary_key=True
    )
    task_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("inspection_tasks.id", ondelete="CASCADE"), primary_key=True
    )
    stop_order: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    route: Mapped[InspectionRoute] = relationship(back_populates="stops")
