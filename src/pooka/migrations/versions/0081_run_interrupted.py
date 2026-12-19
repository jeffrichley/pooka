"""A Run can end `interrupted`.

Revision ID: 0081_run_interrupted
Revises: 0080_wake
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0081_run_interrupted"
down_revision: str | None = "0080_wake"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW = (
    "outcome IS NULL OR outcome IN "
    "('succeeded', 'failed', 'interrupted', 'capped', 'rate-limited', 'refused')"
)


def upgrade() -> None:
    """Apply this revision."""
    with op.batch_alter_table("run") as batch:
        batch.drop_constraint(op.f("ck_run_outcome_known"), type_="check")
        batch.create_check_constraint(op.f("ck_run_outcome_known"), sa.text(_NEW))
