"""The team, team_version, agent and schedule tables.

Revision ID: 0003_team
Revises: 0078_secret
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_team"
down_revision: str | None = "0078_secret"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.create_table(
        "team",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("directory", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_team_workspace_id_workspace"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team")),
        sa.UniqueConstraint("id", "workspace_id", name=op.f("uq_team_id_workspace_id")),
        sa.UniqueConstraint(
            "workspace_id", "name", name=op.f("uq_team_workspace_id_name")
        ),
    )
    op.create_table(
        "team_version",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(), nullable=False),
        sa.Column("team_id", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("shape", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            "version >= 1", name=op.f("ck_team_version_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["team_id", "workspace_id"],
            ["team.id", "team.workspace_id"],
            name=op.f("fk_team_version_team_id_workspace_id_team"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_team_version_workspace_id_workspace"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team_version")),
        sa.UniqueConstraint(
            "id", "workspace_id", name=op.f("uq_team_version_id_workspace_id")
        ),
        sa.UniqueConstraint(
            "team_id", "version", name=op.f("uq_team_version_team_id_version")
        ),
    )
    op.create_table(
        "agent",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(), nullable=False),
        sa.Column("team_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("is_lead", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id", "workspace_id"],
            ["team.id", "team.workspace_id"],
            name=op.f("fk_agent_team_id_workspace_id_team"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_agent_workspace_id_workspace"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent")),
        sa.UniqueConstraint(
            "id", "workspace_id", name=op.f("uq_agent_id_workspace_id")
        ),
        sa.UniqueConstraint("team_id", "name", name=op.f("uq_agent_team_id_name")),
    )
    op.create_table(
        "schedule",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(), nullable=False),
        sa.Column("agent_id", sa.String(), nullable=False),
        sa.Column("cron", sa.String(), nullable=True),
        sa.Column("run_at", sa.String(), nullable=True),
        sa.Column("skip_if_late", sa.Boolean(), nullable=False),
        sa.Column("grace_seconds", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(cron IS NULL) <> (run_at IS NULL)",
            name=op.f("ck_schedule_one_kind_of_time"),
        ),
        sa.ForeignKeyConstraint(
            ["agent_id", "workspace_id"],
            ["agent.id", "agent.workspace_id"],
            name=op.f("fk_schedule_agent_id_workspace_id_agent"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_schedule_workspace_id_workspace"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedule")),
        sa.UniqueConstraint(
            "id", "workspace_id", name=op.f("uq_schedule_id_workspace_id")
        ),
    )
