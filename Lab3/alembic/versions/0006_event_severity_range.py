"""Limit event severity to the range from 0.5 to 1.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = op.f("ck_condition_events_severity_range")


def upgrade() -> None:
    op.drop_constraint(CONSTRAINT, "condition_events", type_="check")
    op.execute("UPDATE condition_events SET severity = 0.5 WHERE severity < 0.5")
    op.create_check_constraint(CONSTRAINT, "condition_events", "severity BETWEEN 0.5 AND 1")


def downgrade() -> None:
    op.drop_constraint(CONSTRAINT, "condition_events", type_="check")
    op.create_check_constraint(CONSTRAINT, "condition_events", "severity BETWEEN 0 AND 1")
