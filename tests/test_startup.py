"""The start-up sequence, steps 1-3 and 6, and the seam steps 4-5 plug into."""

from datetime import timedelta
from pathlib import Path

import pytest

from helpers import FakeClock, read_rows, stamp_database
from pooka.config import Config
from pooka.core.workspace import require_workspace
from pooka.db.migrate import DatabaseNewerError, current_revision, head_revision
from pooka.home import Home
from pooka.init import init_home
from pooka.startup import (
    CHECKS_RUNNING,
    AlreadyServingError,
    RunsStatus,
    ServeLock,
    prepare,
    run_preflights,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def install(home: Path) -> Home:
    installed = Home(home)
    init_home(installed, Config.defaults(dev=True, timezone="UTC"))
    return installed


def backups(install: Home) -> list[Path]:
    return sorted(install.backups.iterdir())


def test_a_second_lock_on_the_same_home_is_refused(install: Home) -> None:
    with ServeLock(install), pytest.raises(AlreadyServingError), ServeLock(install):
        pass


def test_the_lock_is_free_again_once_released(install: Home) -> None:
    with ServeLock(install):
        pass

    with ServeLock(install):
        pass


async def test_start_up_migrates_a_new_home_and_creates_its_workspace(
    install: Home,
) -> None:
    state = await prepare(
        install, Config.defaults(dev=True, timezone="UTC"), FakeClock()
    )

    assert current_revision(install.db_file) == head_revision()
    assert state.health().migrated is True
    await state.close()


async def test_each_start_leaves_a_new_backup(install: Home) -> None:
    config = Config.defaults(dev=True, timezone="UTC")
    clock = FakeClock()
    for _ in range(3):
        state = await prepare(install, config, clock)
        await state.close()
        clock.advance(timedelta(minutes=1))

    # The first start has nothing to back up; each later one takes a copy first.
    assert len(backups(install)) == 2


async def test_a_backup_is_a_readable_copy_of_the_database(install: Home) -> None:
    config = Config.defaults(dev=True, timezone="UTC")
    first = await prepare(install, config, FakeClock())
    await first.close()
    second = await prepare(install, config, FakeClock())
    await second.close()

    (backup,) = backups(install)
    rows = read_rows(backup, "SELECT timezone FROM workspace")
    assert rows == [("UTC",)]


async def test_backups_past_ten_are_pruned_oldest_first(install: Home) -> None:
    config = Config.defaults(dev=True, timezone="UTC")
    clock = FakeClock()
    names: list[str] = []
    for _ in range(14):
        state = await prepare(install, config, clock)
        await state.close()
        names = [p.name for p in backups(install)]
        clock.advance(timedelta(minutes=1))

    assert len(names) == 10
    # 13 backups were taken (none on the first start); 07:01 to 07:03 are gone.
    assert names == sorted(names)
    assert names[0].startswith("pooka-20261218T070400")


async def test_a_database_newer_than_the_code_is_refused(install: Home) -> None:
    config = Config.defaults(dev=True, timezone="UTC")
    state = await prepare(install, config, FakeClock())
    await state.close()
    stamp_database(install.db_file, "9999")

    with pytest.raises(DatabaseNewerError):
        await prepare(install, config, FakeClock())


async def test_a_refused_start_releases_the_lock(install: Home) -> None:
    config = Config.defaults(dev=True, timezone="UTC")
    state = await prepare(install, config, FakeClock())
    await state.close()
    stamp_database(install.db_file, "9999")
    with pytest.raises(DatabaseNewerError):
        await prepare(install, config, FakeClock())

    with ServeLock(install):
        pass


async def test_a_second_start_while_serving_is_refused(install: Home) -> None:
    config = Config.defaults(dev=True, timezone="UTC")
    state = await prepare(install, config, FakeClock())

    with pytest.raises(AlreadyServingError):
        await prepare(install, config, FakeClock())

    await state.close()


async def test_a_database_newer_than_the_code_is_left_untouched(install: Home) -> None:
    config = Config.defaults(dev=True, timezone="UTC")
    state = await prepare(install, config, FakeClock())
    await state.close()
    stamp_database(install.db_file, "9999")
    with pytest.raises(DatabaseNewerError):
        await prepare(install, config, FakeClock())

    assert current_revision(install.db_file) == "9999"


async def test_start_up_keeps_one_workspace_across_starts(install: Home) -> None:
    config = Config.defaults(dev=True, timezone="UTC")
    ids = []
    for _ in range(2):
        state = await prepare(install, config, FakeClock())
        ids.append(state.workspace_id)
        await state.close()

    assert ids[0] == ids[1]


async def test_the_workspace_takes_the_installs_timezone(install: Home) -> None:
    config = Config.defaults(dev=True, timezone="Europe/Dublin")
    state = await prepare(install, config, FakeClock())
    async with state.db.begin() as session:
        workspace = await require_workspace(session, state.workspace_id)
    await state.close()

    assert workspace.timezone == "Europe/Dublin"


async def test_runs_are_allowed_when_no_check_objects(install: Home) -> None:
    state = await prepare(
        install, Config.defaults(dev=True, timezone="UTC"), FakeClock()
    )

    assert state.health().runs == RunsStatus(allowed=True, reason=None)
    await state.close()


async def test_a_failing_check_refuses_runs_with_its_reason(install: Home) -> None:
    async def sandbox_check(_home: Home, _config: Config) -> str | None:
        return "sandbox pre-flight failed"

    state = await prepare(
        install,
        Config.defaults(dev=True, timezone="UTC"),
        FakeClock(),
        preflights=[sandbox_check],
    )

    assert state.health().runs == RunsStatus(
        allowed=False, reason="sandbox pre-flight failed"
    )
    assert state.health().up is True
    await state.close()


async def test_a_refusal_stops_later_checks(install: Home) -> None:
    ran: list[str] = []

    async def first(_home: Home, _config: Config) -> str | None:
        ran.append("first")
        return "no"

    async def second(_home: Home, _config: Config) -> str | None:
        ran.append("second")
        return None

    state = await prepare(
        install,
        Config.defaults(dev=True, timezone="UTC"),
        FakeClock(),
        preflights=[first, second],
    )
    await state.close()

    assert ran == ["first"]


async def test_passing_checks_run_in_order_and_allow_runs(install: Home) -> None:
    ran: list[str] = []

    async def sandbox(_home: Home, _config: Config) -> str | None:
        ran.append("sandbox")
        return None

    async def canary(_home: Home, _config: Config) -> str | None:
        ran.append("canary")
        return None

    state = await prepare(
        install,
        Config.defaults(dev=True, timezone="UTC"),
        FakeClock(),
        preflights=[sandbox, canary],
    )

    assert ran == ["sandbox", "canary"]
    assert state.health().runs.allowed is True
    await state.close()


async def test_a_crashing_check_refuses_runs_but_not_the_server(install: Home) -> None:
    async def broken(_home: Home, _config: Config) -> str | None:
        message = "boom"
        raise RuntimeError(message)

    state = await prepare(
        install,
        Config.defaults(dev=True, timezone="UTC"),
        FakeClock(),
        preflights=[broken],
    )

    assert state.health().runs.allowed is False
    await state.close()


async def test_health_says_checks_are_running_until_they_finish(install: Home) -> None:
    state = await prepare(
        install, Config.defaults(dev=True, timezone="UTC"), FakeClock()
    )
    state.runs.refuse(CHECKS_RUNNING)
    during: list[RunsStatus] = []

    async def canary(_home: Home, _config: Config) -> str | None:
        during.append(state.health().runs)
        return None

    await run_preflights(state, [canary])

    assert during == [RunsStatus(allowed=False, reason=CHECKS_RUNNING)]
    assert state.health().runs.allowed is True
    await state.close()


async def test_a_failed_check_replaces_the_checks_running_reason(
    install: Home,
) -> None:
    state = await prepare(
        install, Config.defaults(dev=True, timezone="UTC"), FakeClock()
    )
    state.runs.refuse(CHECKS_RUNNING)

    async def canary(_home: Home, _config: Config) -> str | None:
        return "canary failed: nope"

    await run_preflights(state, [canary])

    assert state.health().runs.reason == "canary failed: nope"
    await state.close()
