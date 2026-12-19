"""The tables.

Every table carries `workspace_id`, every foreign key to another Workspace-owned table is
composite on `(id, workspace_id)` so the database itself refuses a link across
Workspaces (ADR 0004), and every constraint is named, so migrations are stable.
"""

from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    MetaData,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """The declarative base all tables share."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class WorkspaceRow(Base):
    """One Workspace. Its `id` is the `workspace_id` every other table carries."""

    __tablename__ = "workspace"
    __table_args__ = (
        CheckConstraint("auth_mode IN ('api_key', 'plan')", name="auth_mode_known"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    auth_mode: Mapped[str] = mapped_column(String)
    timezone: Mapped[str] = mapped_column(String)


class SecretRow(Base):
    """One Secret: its name and its ciphertext, never the plaintext."""

    __tablename__ = "secret"
    __table_args__ = (ForeignKeyConstraint(["workspace_id"], ["workspace.id"]),)

    workspace_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, primary_key=True)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)


class PersonRow(Base):
    """The bound identity subject of a Workspace. One Person per Workspace."""

    __tablename__ = "person"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id"),
        UniqueConstraint("workspace_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String, ForeignKey("workspace.id"), nullable=False
    )
    subject: Mapped[str] = mapped_column(String, nullable=False)


class TeamRow(Base):
    """A Team. Its shape lives in `team_version`; `directory` is relative to the home."""

    __tablename__ = "team"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id"),
        UniqueConstraint("workspace_id", "name"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String, ForeignKey("workspace.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    directory: Mapped[str] = mapped_column(String, nullable=False)


class TeamVersionRow(Base):
    """One version of a Team's shape, as the JSON document. Import writes version 1."""

    __tablename__ = "team_version"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id"),
        UniqueConstraint("team_id", "version"),
        ForeignKeyConstraint(
            ["team_id", "workspace_id"], ["team.id", "team.workspace_id"]
        ),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String, ForeignKey("workspace.id"), nullable=False
    )
    team_id: Mapped[str] = mapped_column(String, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    shape: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class AgentRow(Base):
    """An Agent of a Team's current version, keyed by the stable id in the shape."""

    __tablename__ = "agent"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id"),
        UniqueConstraint("team_id", "name"),
        ForeignKeyConstraint(
            ["team_id", "workspace_id"], ["team.id", "team.workspace_id"]
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String, ForeignKey("workspace.id"), nullable=False
    )
    team_id: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    is_lead: Mapped[bool] = mapped_column(Boolean, nullable=False)


class ScheduleRow(Base):
    """A Schedule of an Agent's current version, keyed by the stable id in the shape.

    Exactly one of `cron` and `run_at` is set. `run_at` is ISO 8601 in UTC, so the
    text sorts as time does.
    """

    __tablename__ = "schedule"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id"),
        ForeignKeyConstraint(
            ["agent_id", "workspace_id"], ["agent.id", "agent.workspace_id"]
        ),
        CheckConstraint("(cron IS NULL) <> (run_at IS NULL)", name="one_kind_of_time"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String, ForeignKey("workspace.id"), nullable=False
    )
    agent_id: Mapped[str] = mapped_column(String, nullable=False)
    cron: Mapped[str | None] = mapped_column(String, nullable=True)
    run_at: Mapped[str | None] = mapped_column(String, nullable=True)
    skip_if_late: Mapped[bool] = mapped_column(Boolean, nullable=False)
    grace_seconds: Mapped[int] = mapped_column(Integer, nullable=False)


class RunRow(Base):
    """One Run: its start, end and outcome, what it used, and where its transcript is.

    A Run still going has no `ended_at` and no `outcome`. `wake_id` is the wake that
    started it, once the scheduler exists; it is a plain column until the `wake` table
    does. `transcript` is relative to the home.
    """

    __tablename__ = "run"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id"),
        ForeignKeyConstraint(
            ["team_id", "workspace_id"], ["team.id", "team.workspace_id"]
        ),
        ForeignKeyConstraint(
            ["agent_id", "workspace_id"], ["agent.id", "agent.workspace_id"]
        ),
        CheckConstraint(
            "outcome IS NULL OR outcome IN "
            "('succeeded', 'failed', 'capped', 'rate-limited', 'refused')",
            name="outcome_known",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String, ForeignKey("workspace.id"), nullable=False
    )
    team_id: Mapped[str] = mapped_column(String, nullable=False)
    agent_id: Mapped[str] = mapped_column(String, nullable=False)
    wake_id: Mapped[str | None] = mapped_column(String, nullable=True)
    started_at: Mapped[str] = mapped_column(String, nullable=False)
    ended_at: Mapped[str | None] = mapped_column(String, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String, nullable=True)
    model: Mapped[str] = mapped_column(String, nullable=False)
    turns: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cache_creation_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    session_id: Mapped[str | None] = mapped_column(String, nullable=True)
    compactions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    transcript: Mapped[str | None] = mapped_column(String, nullable=True)
    rate_limit_reset_at: Mapped[str | None] = mapped_column(String, nullable=True)
    error: Mapped[str | None] = mapped_column(String, nullable=True)
