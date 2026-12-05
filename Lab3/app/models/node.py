"""IoT sensor nodes installed on plots."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import NodeStatus, db_enum

MIN_INTERVAL_S = 10
MAX_INTERVAL_S = 3600
DEFAULT_INTERVAL_S = 900
OFFLINE_AFTER_INTERVALS = 3  # the same limit as in rule R-09

if TYPE_CHECKING:
    from app.models.plot import Plot


class SensorNode(TimestampMixin, Base):
    """ESP32 node with soil moisture, air temperature/humidity and leaf wetness sensors."""

    __tablename__ = "sensor_nodes"
    __table_args__ = (
        CheckConstraint(
            f"measurement_interval_s BETWEEN {MIN_INTERVAL_S} AND {MAX_INTERVAL_S}",
            name="interval_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"), index=True
    )
    plot_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("plots.id", ondelete="SET NULL"), index=True
    )
    serial_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    status: Mapped[NodeStatus] = mapped_column(
        db_enum(NodeStatus, "node_status"), default=NodeStatus.ACTIVE, nullable=False
    )
    firmware_version: Mapped[str | None] = mapped_column(String(20))
    measurement_interval_s: Mapped[int] = mapped_column(
        SmallInteger, default=DEFAULT_INTERVAL_S, nullable=False
    )
    config_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    calibration: Mapped[dict[str, Any] | None]  # see schemas.nodes.Calibration
    thresholds: Mapped[dict[str, Any] | None]  # see schemas.nodes.NodeThresholds
    device_key_hash: Mapped[str | None] = mapped_column(String(64))
    key_issued_at: Mapped[datetime | None]
    last_seen_at: Mapped[datetime | None]
    last_seq_no: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    plot: Mapped["Plot | None"] = relationship(back_populates="nodes")

    @property
    def is_online(self) -> bool:
        """Whether the node reported recently; a few missed intervals are tolerated."""
        if self.last_seen_at is None:
            return False
        silence = datetime.now(UTC) - self.last_seen_at
        return silence < timedelta(seconds=self.measurement_interval_s * OFFLINE_AFTER_INTERVALS)
