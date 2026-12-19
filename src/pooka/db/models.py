"""The tables.

Every table carries `workspace_id`, every foreign key to another Workspace-owned table is
composite on `(id, workspace_id)` so the database itself refuses a link across
Workspaces (ADR 0004), and every constraint is named, so migrations are stable.
"""

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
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
