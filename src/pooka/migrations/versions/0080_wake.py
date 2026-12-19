"""The wake and schedule_cursor tables, and the run's link to its wake.

Revision ID: 0080_wake
Revises: 0079_run
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0080_wake"
down_revision: str | None = "0079_run"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.create_table(
        "schedule_cursor",
        sa.Column("schedule_id", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(), nullable=False),
        sa.Column("slot_utc", sa.String(), nullable=False),
        sa.Column("slot_local", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["schedule_id", "workspace_id"],
            ["schedule.id", "schedule.workspace_id"],
            name=op.f("fk_schedule_cursor_schedule_id_workspace_id_schedule"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_schedule_cursor_workspace_id_workspace"),
        ),
        sa.PrimaryKeyConstraint("schedule_id", name=op.f("pk_schedule_cursor")),
    )
    op.create_table(
        "wake",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(), nullable=False),
        sa.Column("agent_id", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("schedule_id", sa.String(), nullable=True),
        sa.Column("slot", sa.String(), nullable=True),
        sa.Column("due_at", sa.String(), nullable=False),
        sa.Column("not_before", sa.String(), nullable=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("collapsed_into", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("claimed_at", sa.String(), nullable=True),
        sa.Column("finished_at", sa.String(), nullable=True),
        sa.Column("error", sa.String(), nullable=True),
        sa.CheckConstraint(
            "state IN ('pending', 'claimed', 'finished', 'dead')",
            name=op.f("ck_wake_state_known"),
        ),
        sa.ForeignKeyConstraint(
            ["agent_id", "workspace_id"],
            ["agent.id", "agent.workspace_id"],
            name=op.f("fk_wake_agent_id_workspace_id_agent"),
        ),
        sa.ForeignKeyConstraint(
            ["collapsed_into", "workspace_id"],
            ["wake.id", "wake.workspace_id"],
            name=op.f("fk_wake_collapsed_into_workspace_id_wake"),
        ),
        sa.ForeignKeyConstraint(
            ["schedule_id", "workspace_id"],
            ["schedule.id", "schedule.workspace_id"],
            name=op.f("fk_wake_schedule_id_workspace_id_schedule"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_wake_workspace_id_workspace"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wake")),
        sa.UniqueConstraint("id", "workspace_id", name=op.f("uq_wake_id_workspace_id")),
        sa.UniqueConstraint(
            "schedule_id", "slot", name=op.f("uq_wake_schedule_id_slot")
        ),
    )
    with op.batch_alter_table("run") as batch:
        batch.create_foreign_key(
            op.f("fk_run_wake_id_workspace_id_wake"),
            "wake",
            ["wake_id", "workspace_id"],
            ["id", "workspace_id"],
        )
