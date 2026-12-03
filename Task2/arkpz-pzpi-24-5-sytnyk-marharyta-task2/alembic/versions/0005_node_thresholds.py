"""Add local thresholds of nodes and reset incomplete calibrations.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "sensor_nodes",
        sa.Column(
            "thresholds",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=True,
        ),
    )
    # Old calibrations have no moisture values, so such nodes must be calibrated again.
    op.execute(
        "UPDATE sensor_nodes SET calibration = NULL, config_version = config_version + 1 "
        "WHERE calibration IS NOT NULL AND NOT calibration ? 'soil_moisture_dry_pct'"
    )


def downgrade() -> None:
    op.drop_column("sensor_nodes", "thresholds")
