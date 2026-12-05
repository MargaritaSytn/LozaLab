"""Store leaf wetness as a dry/wet state.

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("measurements", "leaf_wetness_pct", new_column_name="leaf_is_wet")
    op.execute(
        "ALTER TABLE measurements ALTER COLUMN leaf_is_wet TYPE BOOLEAN USING leaf_is_wet >= 50"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE measurements ALTER COLUMN leaf_is_wet TYPE NUMERIC(5, 2) "
        "USING CASE WHEN leaf_is_wet THEN 100 WHEN NOT leaf_is_wet THEN 0 END"
    )
    op.alter_column("measurements", "leaf_is_wet", new_column_name="leaf_wetness_pct")
