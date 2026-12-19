"""The workspace table.

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.create_table(
        "workspace",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("auth_mode", sa.String(), nullable=False),
        sa.Column("timezone", sa.String(), nullable=False),
        sa.CheckConstraint(
            "auth_mode IN ('api_key', 'plan')",
            name=op.f("ck_workspace_auth_mode_known"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspace")),
    )
