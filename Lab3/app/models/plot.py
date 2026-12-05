"""Vineyard plots."""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.farm import Farm
    from app.models.node import SensorNode


class Plot(TimestampMixin, Base):
    """A homogeneous part of a vineyard with its own contour on the map."""

    __tablename__ = "plots"
    __table_args__ = (
        UniqueConstraint("farm_id", "code"),
        CheckConstraint("importance_factor BETWEEN 0.8 AND 1.2", name="importance_range"),
        CheckConstraint("area_ha IS NULL OR area_ha > 0", name="area_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    grape_variety: Mapped[str | None] = mapped_column(String(100))
    planting_year: Mapped[int | None] = mapped_column(SmallInteger)
    area_ha: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    importance_factor: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), default=Decimal("1.00"), nullable=False
    )
    contour: Mapped[dict[str, Any] | None]  # GeoJSON Polygon, WGS 84
    centroid_lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    centroid_lon: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))

    farm: Mapped["Farm"] = relationship(back_populates="plots")
    nodes: Mapped[list["SensorNode"]] = relationship(back_populates="plot")
