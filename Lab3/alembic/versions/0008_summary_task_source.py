"""Rename the task source "llm" to "summary".

Draft tasks are proposed by a condition summary; the summary is built by a
template now and may be built by a language model later, so the source names
the feature rather than the technology.

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = op.f("ck_inspection_tasks_task_source")


def _replace_source(old: str, new: str, allowed: str) -> None:
    op.drop_constraint(CONSTRAINT, "inspection_tasks", type_="check")
    op.execute(f"UPDATE inspection_tasks SET source = '{new}' WHERE source = '{old}'")
    op.create_check_constraint(CONSTRAINT, "inspection_tasks", f"source IN ({allowed})")


def upgrade() -> None:
    _replace_source("llm", "summary", "'rule', 'manual', 'summary'")


def downgrade() -> None:
    _replace_source("summary", "llm", "'rule', 'manual', 'llm'")
