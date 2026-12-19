"""The credential check: a tiny real Run of the agent runtime, faked at the worker seam."""

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest

from helpers import FakeClock
from helpers_proxy import FakeUpstream, FixedCredential, serving, upstream_app
from helpers_secrets import MemoryKeyStore
from pooka.canary import Observed, check_credential, check_installed_credential
from pooka.config import Config
from pooka.core.secrets import SqliteSecretStore
from pooka.db.migrate import upgrade
from pooka.home import Home
from pooka.init import init_home
from pooka.keystore import keychain_service
from pooka.proxy import MODEL_CREDENTIAL, Credential, ProxyUnavailableError
from pooka.run_contract import ResultEvent, RunSpec, StartedEvent
from pooka.startup import prepare

pytestmark = pytest.mark.anyio


@pytest.fixture
async def upstream() -> AsyncIterator[tuple[FakeUpstream, str]]:
    fake = FakeUpstream()
    async with serving(upstream_app(fake)) as url:
        yield fake, url


def real(mode: str = "api_key") -> FixedCredential:
    return FixedCredential(Credential(mode=mode, value="real-credential"))  # type: ignore[arg-type]  # a literal mode


class RuntimeStandIn:
    """Plays the runtime: sends one request through the proxy as the worker would, then
    ends the Run with the given outcome. Keeps what it was handed."""

    def __init__(self, outcome: str = "succeeded", *, probe: bool = False) -> None:
        self.probe = probe
        self.outcome = outcome
        self.spec: RunSpec | None = None
        self.folder_existed = False

    async def __call__(self, spec: RunSpec) -> Observed:
        self.spec = spec
        self.folder_existed = Path(spec.cwd).is_dir()
        async with httpx.AsyncClient() as http:
            if self.probe:
                await http.head(f"{spec.proxy_url}/api/hello")
            await http.post(
                f"{spec.proxy_url}/v1/messages",
                json={"model": spec.model},
                headers={"authorization": f"Bearer {spec.proxy_token}"},
            )
        result = ResultEvent(outcome=self.outcome, error="body text: SECRET-BODY")  # type: ignore[arg-type]  # a literal outcome
        return Observed([StartedEvent(), result])


async def check(
    home: Home, credentials: object, url: str, stand_in: RuntimeStandIn
) -> str | None:
    return await check_credential(
        credentials,  # type: ignore[arg-type]  # a CredentialSource
        home=home,
        model="canary-model",
        upstream=url,
        launcher=stand_in,
    )


@pytest.fixture
def installed(home: Path) -> Home:
    installed = Home(home)
    init_home(installed, Config.defaults(dev=True, timezone="UTC"))
    return installed


async def test_a_run_that_succeeds_passes_and_goes_through_the_proxy_with_the_real_credential(
    installed: Home, upstream: tuple[FakeUpstream, str]
) -> None:
    fake, url = upstream
    stand_in = RuntimeStandIn()

    assert await check(installed, real(), url, stand_in) is None

    assert fake.received[0].headers["x-api-key"] == "real-credential"
    spec = stand_in.spec
    assert spec is not None
    assert spec.model == "canary-model"
    assert spec.allowed_tools == []
    assert spec.caps.turns == 1
    assert spec.caps.wall_clock_seconds <= 60
    assert spec.prompt is not None
    assert "real-credential" not in spec.model_dump_json()


async def test_the_throwaway_folder_is_under_the_runtime_area_and_removed_after(
    installed: Home, upstream: tuple[FakeUpstream, str]
) -> None:
    _, url = upstream
    stand_in = RuntimeStandIn()

    await check(installed, real(), url, stand_in)

    assert stand_in.spec is not None
    assert Path(stand_in.spec.cwd).is_relative_to(installed.runtime)
    assert stand_in.folder_existed
    assert not Path(stand_in.spec.cwd).exists()
    assert list(installed.runtime.iterdir()) == []


async def test_a_rate_limit_counts_as_a_valid_credential(
    installed: Home, upstream: tuple[FakeUpstream, str]
) -> None:
    fake, url = upstream
    fake.status = 429

    stand_in = RuntimeStandIn(outcome="rate-limited")
    assert await check(installed, real(), url, stand_in) is None


@pytest.mark.parametrize("status", [401, 403])
async def test_a_refused_credential_gives_a_reason(
    installed: Home, upstream: tuple[FakeUpstream, str], status: int
) -> None:
    fake, url = upstream
    fake.status = status

    reason = await check(installed, real(), url, RuntimeStandIn("failed"))

    assert reason is not None
    assert "refused" in reason
    assert str(status) in reason
    assert "real-credential" not in reason


async def test_another_failure_gives_a_reason_with_no_body_in_it(
    installed: Home, upstream: tuple[FakeUpstream, str]
) -> None:
    fake, url = upstream
    fake.status = 500

    reason = await check(installed, real(), url, RuntimeStandIn("failed"))

    assert reason is not None
    assert "500" in reason
    assert "SECRET-BODY" not in reason


async def test_a_worker_that_timed_out_gives_a_reason(installed: Home) -> None:
    async def timed_out(_spec: RunSpec) -> Observed:
        return Observed([], "the canary worker timed out")

    reason = await check_credential(
        real(), home=installed, model="m", launcher=timed_out
    )

    assert reason is not None
    assert "timed out" in reason


async def test_a_run_with_no_result_gives_a_reason(installed: Home) -> None:
    async def silent(_spec: RunSpec) -> Observed:
        return Observed([], "boom")

    reason = await check_credential(real(), home=installed, model="m", launcher=silent)

    assert reason is not None


async def test_a_missing_credential_gives_the_advice_and_starts_no_run(
    installed: Home,
) -> None:
    stand_in = RuntimeStandIn()

    class NoCredential:
        async def current(self) -> Credential:
            message = "none"
            raise ProxyUnavailableError(message)

    reason = await check(installed, NoCredential(), "http://127.0.0.1:1", stand_in)

    assert reason is not None
    assert "pooka secret set model-credential" in reason
    assert stand_in.spec is None


async def test_an_install_the_server_has_not_started_yet_has_no_credential_to_check(
    home: Path,
) -> None:
    installed = Home(home)
    config = Config.defaults(dev=True, timezone="UTC")
    init_home(installed, config)

    unmigrated = await check_installed_credential(
        installed, config, keys=MemoryKeyStore()
    )
    upgrade(installed.db_file)
    migrated = await check_installed_credential(
        installed, config, keys=MemoryKeyStore()
    )

    assert unmigrated is not None
    assert migrated is not None
    assert "pooka serve" in unmigrated
    assert "pooka serve" in migrated


async def test_the_installed_check_uses_the_installs_own_stored_credential(
    home: Path, upstream: tuple[FakeUpstream, str]
) -> None:
    fake, url = upstream
    installed = Home(home)
    config = Config.defaults(dev=True, timezone="UTC")
    init_home(installed, config)
    keys = MemoryKeyStore()
    state = await prepare(installed, config, FakeClock())
    store = SqliteSecretStore(
        keys, service=keychain_service(config.install_name, installed)
    )
    async with state.db.begin() as session:
        await store.set(session, state.workspace_id, MODEL_CREDENTIAL, "stored-key")
    await state.close()

    reason = await check_installed_credential(
        installed, config, keys=keys, upstream=url, launcher=RuntimeStandIn()
    )

    assert reason is None
    assert fake.received[0].headers["x-api-key"] == "stored-key"


async def test_the_clis_unauthenticated_probe_is_not_a_refused_credential(
    installed: Home, upstream: tuple[FakeUpstream, str]
) -> None:
    _, url = upstream

    stand_in = RuntimeStandIn(probe=True)
    assert await check(installed, real(), url, stand_in) is None
