"""Store the measurement interval in seconds (10 s to 60 min).

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = op.f("ck_sensor_nodes_interval_range")


def upgrade() -> None:
    op.drop_constraint(CONSTRAINT, "sensor_nodes", type_="check")
    op.alter_column(
        "sensor_nodes", "measurement_interval_min", new_column_name="measurement_interval_s"
    )
    # Intervals above the new 60 minute limit are reduced to it.
    op.execute(
        "UPDATE sensor_nodes SET measurement_interval_s = LEAST(measurement_interval_s * 60, 3600)"
    )
    op.create_check_constraint(
        CONSTRAINT, "sensor_nodes", "measurement_interval_s BETWEEN 10 AND 3600"
    )


def downgrade() -> None:
    op.drop_constraint(CONSTRAINT, "sensor_nodes", type_="check")
    # Intervals below the old 5 minute limit are raised to it.
    op.execute(
        "UPDATE sensor_nodes SET measurement_interval_s = GREATEST(measurement_interval_s / 60, 5)"
    )
    op.alter_column(
        "sensor_nodes", "measurement_interval_s", new_column_name="measurement_interval_min"
    )
    op.create_check_constraint(
        CONSTRAINT, "sensor_nodes", "measurement_interval_min BETWEEN 5 AND 240"
    )
