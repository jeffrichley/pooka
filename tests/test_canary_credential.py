"""The credential check: one minimal real request through the proxy, no canary Run."""

import json
from collections.abc import AsyncIterator

import pytest

from helpers_proxy import FakeUpstream, FixedCredential, serving, upstream_app
from pooka.canary import check_credential
from pooka.proxy import Credential, ProxyUnavailableError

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
