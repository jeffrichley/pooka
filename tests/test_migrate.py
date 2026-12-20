import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig

import pooka
from helpers import read_rows, stamp_database
from pooka.db.migrate import (
    DatabaseNewerError,
    current_revision,
    head_revision,
    require_not_newer,
    upgrade,
)

MIGRATIONS_DIR = Path(pooka.__file__).parent / "migrations"


def test_upgrading_an_empty_database_reaches_head(tmp_path: Path) -> None:
    db_file = tmp_path / "pooka.db"

    upgrade(db_file)

    assert current_revision(db_file) == head_revision()


def test_a_missing_database_is_not_newer(tmp_path: Path) -> None:
    require_not_newer(tmp_path / "pooka.db")


def test_a_database_at_head_is_not_newer(tmp_path: Path) -> None:
    db_file = tmp_path / "pooka.db"
    upgrade(db_file)

    require_not_newer(db_file)


def test_a_database_stamped_with_an_unknown_revision_is_newer(tmp_path: Path) -> None:
    db_file = tmp_path / "pooka.db"
    upgrade(db_file)
    stamp_database(db_file, "9999")

    with pytest.raises(DatabaseNewerError):
        require_not_newer(db_file)


def test_every_workspace_table_has_a_primary_key_that_includes_workspace_id(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "pooka.db"
    upgrade(db_file)
    connection = sqlite3.connect(db_file)
    tables = [
        name
        for (name,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
        )
        if name != "workspace"
    ]

    keyless = [
        table
        for table in tables
        if "workspace_id"
        not in {
            column[1]
            for column in connection.execute(f"PRAGMA table_info({table})")  # noqa: S608 (table names read from sqlite_master)
            if column[5]
        }
    ]
    connection.close()

    assert tables
    assert keyless == []


def test_teams_that_existed_before_hues_get_theirs_in_name_order(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "pooka.db"
    config = AlembicConfig()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")
    command.upgrade(config, "0081_run_interrupted")
    with closing(sqlite3.connect(db_file)) as connection, connection:
        connection.execute("INSERT INTO workspace VALUES ('w', 'plan', 'UTC')")
        connection.executemany(
            "INSERT INTO team VALUES (?, 'w', ?, ?)",
            [(f"id-{n}", name, f"teams/{name}") for n, name in enumerate("bacdefgh")],
        )

    upgrade(db_file)

    rows = read_rows(db_file, "SELECT name, hue FROM team ORDER BY name")
    assert rows == list(zip("abcdefgh", [1, 2, 3, 4, 5, 6, 1, 2], strict=True))
