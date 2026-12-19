"""The credential check: one minimal real request through the proxy, no canary Run."""

import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from helpers import FakeClock
from helpers_proxy import FakeUpstream, FixedCredential, serving, upstream_app
from helpers_secrets import MemoryKeyStore
from pooka.canary import check_credential, check_installed_credential
from pooka.config import Config
from pooka.core.secrets import SqliteSecretStore
from pooka.db.migrate import upgrade
from pooka.home import Home
from pooka.init import init_home
from pooka.keystore import keychain_service
from pooka.proxy import MODEL_CREDENTIAL, Credential, ProxyUnavailableError
from pooka.startup import prepare

pytestmark = pytest.mark.anyio


@pytest.fixture
async def upstream() -> AsyncIterator[tuple[FakeUpstream, str]]:
    fake = FakeUpstream()
    async with serving(upstream_app(fake)) as url:
        yield fake, url


def real(mode: str = "api_key") -> FixedCredential:
    return FixedCredential(Credential(mode=mode, value="real-credential"))  # type: ignore[arg-type]  # a literal mode


async def test_a_success_passes_and_sends_one_tiny_request_with_the_real_credential(
    upstream: tuple[FakeUpstream, str],
) -> None:
    fake, url = upstream

    reason = await check_credential(real(), model="canary-model", upstream=url)

    assert reason is None
    assert len(fake.received) == 1
    sent = fake.received[0]
    assert sent.path == "/v1/messages"
    assert sent.headers["x-api-key"] == "real-credential"
    body = json.loads(sent.body)
    assert body["model"] == "canary-model"
    assert body["max_tokens"] <= 16


async def test_a_rate_limit_counts_as_a_valid_credential(
    upstream: tuple[FakeUpstream, str],
) -> None:
    fake, url = upstream
    fake.status = 429

    assert await check_credential(real(), model="m", upstream=url) is None


@pytest.mark.parametrize("status", [401, 403])
async def test_a_refused_credential_gives_a_reason(
    upstream: tuple[FakeUpstream, str], status: int
) -> None:
    fake, url = upstream
    fake.status = status

    reason = await check_credential(real(), model="m", upstream=url)

    assert reason is not None
    assert str(status) in reason
    assert "real-credential" not in reason


async def test_another_failure_gives_a_reason_too(
    upstream: tuple[FakeUpstream, str],
) -> None:
    fake, url = upstream
    fake.status = 500

    assert await check_credential(real(), model="m", upstream=url) is not None


async def test_an_unreachable_model_api_gives_a_reason() -> None:
    reason = await check_credential(real(), model="m", upstream="http://127.0.0.1:1")

    assert reason is not None


async def test_a_missing_credential_gives_the_advice_and_calls_nothing(
    upstream: tuple[FakeUpstream, str],
) -> None:
    fake, url = upstream

    class NoCredential:
        async def current(self) -> Credential:
            message = "none"
            raise ProxyUnavailableError(message)

    reason = await check_credential(NoCredential(), model="m", upstream=url)

    assert reason is not None
    assert "pooka secret set model-credential" in reason
    assert fake.received == []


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
        installed, config, keys=keys, upstream=url
    )

    assert reason is None
    assert fake.received[0].headers["x-api-key"] == "stored-key"
