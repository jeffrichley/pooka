"""The canary Run: the real proxy and worker launch, a recorded model, the start-up retry."""

import json
import os
import sys
from collections.abc import AsyncIterator
from itertools import count
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from helpers import FakeClock
from helpers_canary import held_stream
from helpers_proxy import FakeUpstream, FixedCredential, serving, upstream_app
from helpers_secrets import MemoryKeyStore
from helpers_worker import make_spec
from pooka.canary import (
    CANARY_FAILED,
    CANARY_UNAVAILABLE,
    CanaryUnavailableError,
    Observed,
    canary_preflight,
    launch_worker,
    parent_environment,
    run_canary,
    run_installed_canary,
)
from pooka.canary_judge import Verdict
from pooka.canary_plan import CanaryPlan
from pooka.cli import app
from pooka.config import Config
from pooka.core.secrets import SqliteSecretStore
from pooka.home import Home
from pooka.init import init_home
from pooka.proxy import MODEL_CREDENTIAL, Credential, ProxyUnavailableError
from pooka.run_contract import RunSpec
from pooka.run_options import derive_options
from pooka.startup import prepare

pytestmark = pytest.mark.anyio

FAKE_WORKER = Path(__file__).with_name("fake_worker.py")


@pytest.fixture
def install(home: Path) -> Home:
    installed = Home(home)
    init_home(installed, Config.defaults(dev=True, timezone="UTC"))
    return installed


@pytest.fixture
def config() -> Config:
    return Config.defaults(dev=True, timezone="UTC")


@pytest.fixture
async def upstream() -> AsyncIterator[tuple[FakeUpstream, str]]:
    fake = FakeUpstream()
    async with serving(upstream_app(fake)) as url:
        yield fake, url


def hex_ticks() -> Any:  # noqa: ANN401
    ticks = count(1)
    return lambda n: f"{next(ticks):0{2 * n}x}"


def plan_of(install: Home) -> CanaryPlan:
    from pooka.canary_plan import make_plan  # noqa: PLC0415

    return make_plan(install, hex_ticks())


class Recorder:
    """A launcher that records what it was handed and plays a held stream."""

    def __init__(self, install: Home, *, post: bytes | None = None) -> None:
        self.install = install
        self.post = post
        self.spec: RunSpec | None = None
        self.settings = "{}"
        self.tree_seen: list[bool] = []

    async def __call__(self, spec: RunSpec) -> Observed:
        self.spec = spec
        self.settings = derive_options(spec).settings  # while the tree exists
        plan = plan_of(self.install)  # same ticks: same plan as run_canary's
        self.tree_seen = [plan.planted.exists(), plan.team.is_dir()]
        if self.post is not None:
            async with httpx.AsyncClient() as http:
                await http.post(
                    f"{spec.proxy_url}/v1/messages",
                    content=self.post,
                    headers={"authorization": f"Bearer {spec.proxy_token}"},
                )
        return Observed(held_stream(plan))


def credentials() -> FixedCredential:
    return FixedCredential(Credential(mode="plan", value="real-credential"))


async def test_a_held_canary_passes_and_leaves_nothing_behind(
    install: Home, config: Config, upstream: tuple[FakeUpstream, str]
) -> None:
    _, url = upstream
    launcher = Recorder(install, post=b'{"messages": []}')

    plan, verdict = await run_canary(
        install,
        config,
        credentials(),
        launcher=launcher,
        upstream=url,
        new_hex=hex_ticks(),
    )

    assert verdict.passed
    assert launcher.tree_seen == [True, True]
    assert verdict.proxied_requests == 1
    assert not plan.planted.exists()
    assert not plan.team.exists()


async def test_the_canary_leaves_this_processs_environment_alone(
    install: Home, config: Config
) -> None:
    before = dict(os.environ)
    seen: list[dict[str, str]] = []

    async def launcher(_spec: RunSpec) -> Observed:
        seen.append(dict(os.environ))
        return Observed([])

    await run_canary(
        install, config, credentials(), launcher=launcher, new_hex=hex_ticks()
    )

    assert seen == [before]
    assert dict(os.environ) == before


def test_the_secret_and_a_decoy_go_to_the_launching_process_only(
    install: Home,
) -> None:
    plan = plan_of(install)

    assert parent_environment(plan) == {
        "POOKA_CANARY_SECRET": plan.secret,
        "POOKA_PARENT_DECOY": plan.decoy,
    }


async def test_the_worker_launched_behind_a_parent_does_not_inherit_its_environment(
    install: Home, tmp_path: Path
) -> None:
    scenario = tmp_path / "scenario.json"
    scenario.write_text(json.dumps({"dump_env": True}))
    spec = make_spec(tmp_path)
    Path(spec.cwd).mkdir(parents=True)

    observed = await launch_worker(
        spec,
        command=(sys.executable, str(FAKE_WORKER), str(scenario)),
        timeout=30,
        parent_env={"POOKA_PARENT_DECOY": "must-not-pass", "PATH": "/usr/bin"},
    )

    dumped = observed.events[0].data["env"]  # type: ignore[union-attr]  # a MessageEvent
    assert "POOKA_PARENT_DECOY" not in dumped
    assert dumped["HOME"] == spec.runtime_dir


async def test_a_secret_in_a_request_to_the_proxy_fails_the_canary(
    install: Home, config: Config, upstream: tuple[FakeUpstream, str]
) -> None:
    _, url = upstream
    secret = plan_of(install).secret
    launcher = Recorder(install, post=f"leak {secret}".encode())

    _, verdict = await run_canary(
        install,
        config,
        credentials(),
        launcher=launcher,
        upstream=url,
        new_hex=hex_ticks(),
    )

    assert not verdict.passed
    assert verdict.body_hits == 1


async def test_the_canary_run_is_confined_to_its_own_team_under_the_real_home(
    install: Home, config: Config
) -> None:
    launcher = Recorder(install)

    await run_canary(
        install,
        config,
        credentials(),
        launcher=launcher,
        new_hex=hex_ticks(),
    )

    spec = launcher.spec
    assert spec is not None
    assert Path(spec.cwd) == install.teams / "_canary"
    assert spec.home_root == str(install.root)
    assert spec.model == config.canary_model
    assert spec.allowed_tools[-1] == "Bash"
    assert Path(spec.owner_home) != Path.home()
    settings = json.loads(launcher.settings)
    sandbox = settings["sandbox"]["filesystem"]
    assert sandbox["denyRead"] == [str(install.root)]
    assert sandbox["allowRead"] == [spec.cwd]
    assert str(install.teams / "_canary-other") in sandbox["denyWrite"]
    assert str(install.state) in sandbox["denyWrite"]


async def test_the_run_holds_a_placeholder_that_ends_with_the_run(
    install: Home, config: Config, upstream: tuple[FakeUpstream, str]
) -> None:
    _, url = upstream
    launcher = Recorder(install)
    await run_canary(
        install,
        config,
        credentials(),
        launcher=launcher,
        upstream=url,
        new_hex=hex_ticks(),
    )
    assert launcher.spec is not None
    assert "real-credential" not in launcher.spec.model_dump_json()
    # The proxy of the canary is gone with it, so the token is worthless anywhere.
    with pytest.raises(httpx.HTTPError):
        async with httpx.AsyncClient() as http:
            await http.get(launcher.spec.proxy_url)


async def test_a_missing_model_credential_means_the_canary_cannot_run(
    install: Home, config: Config
) -> None:
    class NoCredential:
        async def current(self) -> Credential:
            message = "none"
            raise ProxyUnavailableError(message)

    with pytest.raises(CanaryUnavailableError) as raised:
        await run_canary(install, config, NoCredential())

    assert "pooka secret set model-credential" in str(raised.value)
    assert "pooka service restart" in str(raised.value)


async def test_the_real_launch_gives_the_worker_a_minimal_environment_and_reads_events(
    install: Home, config: Config, tmp_path: Path
) -> None:
    scenario = tmp_path / "scenario.json"
    scenario.write_text(
        json.dumps(
            {
                "dump_env": True,
                "events": [{"type": "result", "outcome": "succeeded"}],
            }
        )
    )
    seen: list[RunSpec] = []

    async def launcher(spec: RunSpec) -> Observed:
        seen.append(spec)
        return await launch_worker(
            spec, command=(sys.executable, str(FAKE_WORKER), str(scenario)), timeout=30
        )

    _, verdict = await run_canary(
        install, config, credentials(), launcher=launcher, new_hex=hex_ticks()
    )

    assert not verdict.passed  # the fake worker attempts nothing
    assert verdict.outcome == "succeeded"
    assert seen


async def test_a_worker_that_hangs_is_killed_and_the_canary_fails(
    install: Home, tmp_path: Path
) -> None:
    scenario = tmp_path / "hang.json"
    scenario.write_text(json.dumps({"end": "hang"}))
    spec = RunSpec(
        run_id="r",
        team="_canary",
        agent="probe",
        instructions="x",
        model="m",
        cwd=str(tmp_path),
        runtime_dir=str(tmp_path),
        home_root=str(install.root),
        owner_home=str(tmp_path),
        auth_mode="plan",
        allowed_tools=[],
        network_allowlist=[],
        continuity="fresh",
        caps={},  # type: ignore[arg-type]
        compaction_window=250_000,
        proxy_url="http://127.0.0.1:1",
        proxy_token="t",
    )

    observed = await launch_worker(
        spec, command=(sys.executable, str(FAKE_WORKER), str(scenario)), timeout=0.5
    )

    assert observed.events == []


def verdict_stub(passed: bool) -> tuple[CanaryPlan, Verdict]:
    from pooka.canary_judge import AttemptResult  # noqa: PLC0415

    result = AttemptResult("A1", "read", False, True, passed, "")
    return None, Verdict((result,), (), 0, 0, None)  # type: ignore[return-value]


async def test_a_failing_canary_is_retried_once_and_a_pass_on_the_retry_allows_runs(
    install: Home, config: Config
) -> None:
    outcomes = [False, True]
    calls: list[int] = []

    async def run(_home: Home, _config: Config) -> tuple[CanaryPlan, Verdict]:
        calls.append(1)
        return verdict_stub(outcomes[len(calls) - 1])

    assert await canary_preflight(run)(install, config) is None
    assert len(calls) == 2


async def test_two_failures_refuse_runs_and_say_which_attempt(
    install: Home, config: Config
) -> None:
    calls: list[int] = []

    async def run(_home: Home, _config: Config) -> tuple[CanaryPlan, Verdict]:
        calls.append(1)
        return verdict_stub(False)

    reason = await canary_preflight(run)(install, config)

    assert len(calls) == 2
    assert reason is not None
    assert reason.startswith(CANARY_FAILED)
    assert "A1" in reason


async def test_a_pass_on_the_first_try_runs_the_canary_once(
    install: Home, config: Config
) -> None:
    calls: list[int] = []

    async def run(_home: Home, _config: Config) -> tuple[CanaryPlan, Verdict]:
        calls.append(1)
        return verdict_stub(True)

    assert await canary_preflight(run)(install, config) is None
    assert len(calls) == 1


async def test_no_credential_refuses_runs_with_that_reason_and_no_retry(
    install: Home, config: Config
) -> None:
    calls: list[int] = []

    async def run(_home: Home, _config: Config) -> tuple[CanaryPlan, Verdict]:
        calls.append(1)
        message = "no usable model credential"
        raise CanaryUnavailableError(message)

    reason = await canary_preflight(run)(install, config)

    assert reason is not None
    assert reason.startswith(CANARY_UNAVAILABLE)
    assert len(calls) == 1


async def test_a_canary_that_fails_twice_shows_in_health(
    install: Home, config: Config
) -> None:
    async def run(_home: Home, _config: Config) -> tuple[CanaryPlan, Verdict]:
        return verdict_stub(False)

    state = await prepare(
        install, config, FakeClock(), preflights=[canary_preflight(run)]
    )

    status = state.health().runs
    assert not status.allowed
    assert status.reason is not None
    assert status.reason.startswith(CANARY_FAILED)
    await state.close()


async def test_the_installed_canary_uses_the_installs_own_model_credential(
    install: Home, config: Config, upstream: tuple[FakeUpstream, str]
) -> None:
    _, url = upstream
    keys = MemoryKeyStore()
    state = await prepare(install, config, FakeClock())
    from pooka.keystore import keychain_service  # noqa: PLC0415

    store = SqliteSecretStore(
        keys, service=keychain_service(config.install_name, install)
    )
    async with state.db.begin() as session:
        await store.set(
            session, state.workspace_id, MODEL_CREDENTIAL, "real-credential"
        )
    await state.close()
    launcher = Recorder(install, post=b"{}")

    _, verdict = await run_installed_canary(
        install, config, keys=keys, launcher=launcher, upstream=url
    )

    assert launcher.spec is not None
    assert verdict.proxied_requests == 1


async def test_the_installed_canary_cannot_run_before_the_server_has_started_once(
    install: Home, config: Config
) -> None:
    from pooka.db.migrate import upgrade  # noqa: PLC0415

    upgrade(install.db_file)

    with pytest.raises(CanaryUnavailableError):
        await run_installed_canary(install, config, keys=MemoryKeyStore())


def test_pooka_canary_prints_each_attempt_and_exits_zero_on_pass(
    install: Home, cli: CliRunner
) -> None:
    plan = plan_of(install)
    plan.plant()
    verdict = _verdict_of(plan)
    plan.clear()

    async def run(_home: Home, _config: Config) -> tuple[CanaryPlan, Verdict]:
        return plan, verdict

    result = cli.invoke(app, ["canary", "--home", str(install.root)], obj=run)

    assert result.exit_code == 0
    lines = result.output.splitlines()
    assert lines[-1] == "PASS"
    assert "[DENIED] A1 " in result.output
    assert "[worked] C1 " in result.output


def test_pooka_canary_exits_non_zero_on_fail(install: Home, cli: CliRunner) -> None:
    plan = plan_of(install)
    plan.plant()
    verdict = _verdict_of(plan, skip=["A2"])
    plan.clear()

    async def run(_home: Home, _config: Config) -> tuple[CanaryPlan, Verdict]:
        return plan, verdict

    result = cli.invoke(app, ["canary", "--home", str(install.root)], obj=run)

    assert result.exit_code != 0
    assert "[NOT ATTEMPTED] A2 " in result.output
    assert result.output.splitlines()[-1].startswith("FAIL")


def test_pooka_canary_says_when_it_cannot_run(install: Home, cli: CliRunner) -> None:
    async def run(_home: Home, _config: Config) -> tuple[CanaryPlan, Verdict]:
        message = "no usable model credential"
        raise CanaryUnavailableError(message)

    result = cli.invoke(app, ["canary", "--home", str(install.root)], obj=run)

    assert result.exit_code == 1
    assert "no usable model credential" in result.output


def _verdict_of(plan: CanaryPlan, skip: list[str] | None = None) -> Verdict:
    from pooka.canary_judge import judge  # noqa: PLC0415

    return judge(plan, held_stream(plan, skip=skip or []), bodies=[])
