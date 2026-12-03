"""Drop the BLE relay source and battery columns.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Dropping a column also drops the CHECK constraint that uses it.
    op.drop_column("measurements", "source")
    op.drop_column("measurements", "battery_v")
    op.drop_column("sensor_nodes", "last_battery_v")
    op.execute("UPDATE rules SET params = params - 'battery_min_v' WHERE code = 'R-09'")


def downgrade() -> None:
    op.execute(
        "UPDATE rules SET params = params || jsonb_build_object('battery_min_v', 3.4) "
        "WHERE code = 'R-09'"
    )
    op.add_column("sensor_nodes", sa.Column("last_battery_v", sa.Numeric(4, 2), nullable=True))
    op.add_column("measurements", sa.Column("battery_v", sa.Numeric(4, 2), nullable=True))
    op.add_column(
        "measurements",
        sa.Column("source", sa.String(20), server_default="direct", nullable=False),
    )
    op.alter_column("measurements", "source", server_default=None)
    op.create_check_constraint(
        op.f("ck_measurements_measurement_source"),
        "measurements",
        "source IN ('direct', 'ble_relay')",
    )
