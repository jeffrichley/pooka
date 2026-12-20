"""A Team has a hue, 1 to 6.

Teams that already exist are given theirs in name order within each Workspace, the way
creation would have: the lowest hue not yet used, wrapping after six.

Revision ID: 0082_team_hue
Revises: 0081_run_interrupted
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0082_team_hue"
down_revision: str | None = "0081_run_interrupted"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_HUES = 6


def upgrade() -> None:
    """Apply this revision."""
    with op.batch_alter_table("team") as batch:
        batch.add_column(sa.Column("hue", sa.Integer(), nullable=True))

    connection = op.get_bind()
    team = sa.table(
        "team",
        sa.column("id", sa.String),
        sa.column("workspace_id", sa.String),
        sa.column("name", sa.String),
        sa.column("hue", sa.Integer),
    )
    rows = connection.execute(
        sa.select(team.c.id, team.c.workspace_id).order_by(
            team.c.workspace_id, team.c.name
        )
    ).all()
    position: dict[str, int] = {}
    for team_id, workspace_id in rows:
        index = position.get(workspace_id, 0)
        position[workspace_id] = index + 1
        connection.execute(
            sa.update(team)
            .where(team.c.id == team_id, team.c.workspace_id == workspace_id)
            .values(hue=index % _HUES + 1)
        )

    with op.batch_alter_table("team") as batch:
        batch.alter_column("hue", existing_type=sa.Integer(), nullable=False)
        batch.create_check_constraint(
            op.f("ck_team_hue_known"), sa.text("hue BETWEEN 1 AND 6")
        )
