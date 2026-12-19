"""Alembic's environment: sync SQLite, the models' metadata, the URL from outside."""

import os

from alembic import context
from sqlalchemy import create_engine

from pooka.db.models import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_online() -> None:
    """Run migrations against the database `sqlalchemy.url` or `POOKA_DB_URL` names."""
    url = config.get_main_option("sqlalchemy.url") or os.environ["POOKA_DB_URL"]
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            # SQLite cannot alter most things in place; batch mode rebuilds the table.
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations_online()
