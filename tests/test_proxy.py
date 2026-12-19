"""The key-injecting proxy, against a local fake upstream."""

from collections.abc import AsyncIterator
from pathlib import Path

import anyio
import httpx
import pytest
from structlog.testing import capture_logs

from helpers_proxy import FakeUpstream, FixedCredential, serving, upstream_app
from helpers_runs import play, seed_server, success, supervisor_for
from helpers_secrets import MemoryKeyStore
from pooka.config import Config
from pooka.core.secrets import SqliteSecretStore
from pooka.core.workspace import set_auth_mode
from pooka.proxy import (
    MODEL_CREDENTIAL,
    Credential,
    CredentialSource,
    PlaceholderTokens,
    ProxyUnavailableError,
    StoredCredential,
    create_proxy_app,
)
from pooka.serve import build_proxy_server, proxy_url
from pooka.startup import ServerState

pytestmark = pytest.mark.anyio

REAL_KEY = "sk-real-credential-9f3a"
BODY = b'{"messages": [{"role": "user", "content": "the private prompt"}]}'
CLI_BETA = "claude-code-20250219,interleaved-thinking-2025-05-14"


@pytest.fixture
async def upstream() -> AsyncIterator[FakeUpstream]:
    fake = FakeUpstream()
    async with serving(upstream_app(fake)) as url:
        fake.url = url
        yield fake


class Rig:
    """A proxy wired to the fake upstream, a token registry and a body observer."""

    def __init__(self, upstream: FakeUpstream, source: CredentialSource) -> None:
        self.tokens = PlaceholderTokens()
        self.seen: list[tuple[str, bytes]] = []
        self.app = create_proxy_app(
            tokens=self.tokens,
            credentials=source,
            observer=lambda run_id, body: self.seen.append((run_id, body)),
            upstream=upstream.url,
        )

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://proxy"
        )


def plan(upstream: FakeUpstream) -> Rig:
    return Rig(upstream, FixedCredential(Credential(mode="plan", value=REAL_KEY)))


def api_key(upstream: FakeUpstream) -> Rig:
    return Rig(upstream, FixedCredential(Credential(mode="api_key", value=REAL_KEY)))


async def post(
    rig: Rig, token: str | None, headers: dict[str, str] | None = None
) -> httpx.Response:
    sent = {"anthropic-version": "2023-06-01", **(headers or {})}
    if token is not None:
        sent.setdefault("authorization", f"Bearer {token}")
    async with rig.client() as http:
        return await http.post("/v1/messages?beta=true", content=BODY, headers=sent)


async def test_a_plan_token_goes_upstream_as_bearer_with_the_oauth_beta(
    upstream: FakeUpstream,
) -> None:
    rig = plan(upstream)
    token = rig.tokens.issue("run-1")

    response = await post(rig, token, {"anthropic-beta": CLI_BETA})

    assert response.status_code == 200
    got = upstream.received[0]
    assert got.headers["authorization"] == f"Bearer {REAL_KEY}"
    assert "x-api-key" not in got.headers
    assert got.headers["anthropic-beta"] == f"{CLI_BETA},oauth-2025-04-20"
    assert got.headers["anthropic-version"] == "2023-06-01"


async def test_the_oauth_beta_is_added_once_and_when_the_cli_sent_none(
    upstream: FakeUpstream,
) -> None:
    rig = plan(upstream)
    token = rig.tokens.issue("run-1")

    await post(rig, token, {"anthropic-beta": "a, oauth-2025-04-20 ,b"})
    await post(rig, token)

    assert upstream.received[0].headers["anthropic-beta"] == "a,oauth-2025-04-20,b"
    assert upstream.received[1].headers["anthropic-beta"] == "oauth-2025-04-20"


async def test_an_api_key_goes_upstream_as_x_api_key_with_the_beta_untouched(
    upstream: FakeUpstream,
) -> None:
    rig = api_key(upstream)
    token = rig.tokens.issue("run-1")

    await post(rig, token, {"anthropic-beta": CLI_BETA})

    got = upstream.received[0]
    assert got.headers["x-api-key"] == REAL_KEY
    assert "authorization" not in got.headers
    assert got.headers["anthropic-beta"] == CLI_BETA


@pytest.mark.parametrize("mode", ["plan", "api_key"])
async def test_the_placeholder_never_reaches_upstream(
    upstream: FakeUpstream, mode: str
) -> None:
    rig = plan(upstream) if mode == "plan" else api_key(upstream)
    token = rig.tokens.issue("run-1")

    await post(rig, token)
    await post(rig, None, {"x-api-key": token})

    assert len(upstream.received) == 2
    for got in upstream.received:
        assert token not in str(got.headers)
        assert token.encode() not in got.body


async def test_a_run_may_send_its_placeholder_as_x_api_key(
    upstream: FakeUpstream,
) -> None:
    rig = plan(upstream)
    token = rig.tokens.issue("run-1")

    response = await post(rig, None, {"x-api-key": token})

    assert response.status_code == 200
    assert upstream.received[0].headers["authorization"] == f"Bearer {REAL_KEY}"
    assert "x-api-key" not in upstream.received[0].headers


async def test_method_path_query_and_body_pass_through(upstream: FakeUpstream) -> None:
    rig = plan(upstream)

    await post(rig, rig.tokens.issue("run-1"))

    got = upstream.received[0]
    assert (got.method, got.path, got.query) == ("POST", "/v1/messages", "beta=true")
    assert got.body == BODY


@pytest.mark.parametrize("token", ["pooka-run-never-issued", None])
async def test_an_unknown_or_missing_placeholder_is_refused(
    upstream: FakeUpstream, token: str | None
) -> None:
    rig = plan(upstream)
    rig.tokens.issue("run-1")

    response = await post(rig, token)

    assert response.status_code == 401
    assert upstream.received == []
    assert rig.seen == []


async def test_a_placeholder_is_refused_once_its_run_has_ended(
    upstream: FakeUpstream,
) -> None:
    rig = plan(upstream)
    token = rig.tokens.issue("run-1")
    assert (await post(rig, token)).status_code == 200

    rig.tokens.revoke("run-1")
    response = await post(rig, token)

    assert response.status_code == 401
    assert len(upstream.received) == 1


async def test_requests_are_attributed_to_the_right_run(
    upstream: FakeUpstream,
) -> None:
    rig = plan(upstream)
    first, second = rig.tokens.issue("run-1"), rig.tokens.issue("run-2")

    with capture_logs() as logs:
        await post(rig, second)
        await post(rig, first)

    assert [run for run, _ in rig.seen] == ["run-2", "run-1"]
    assert [e["run_id"] for e in logs if e["event"] == "proxy.request"] == [
        "run-2",
        "run-1",
    ]


async def test_the_observer_sees_each_request_body(upstream: FakeUpstream) -> None:
    rig = plan(upstream)

    await post(rig, rig.tokens.issue("run-1"))

    assert rig.seen == [("run-1", BODY)]


async def test_no_body_or_credential_appears_in_logs(upstream: FakeUpstream) -> None:
    rig = plan(upstream)
    token = rig.tokens.issue("run-1")
    upstream.reply = b'{"echo": "' + REAL_KEY.encode() + b'"}'

    with capture_logs() as logs:
        await post(rig, token)
        await post(rig, "never-issued")

    shown = repr(logs)
    assert logs
    assert "private prompt" not in shown
    assert REAL_KEY not in shown
    assert token not in shown


async def test_a_failed_upstream_is_a_502_and_logs_no_credential() -> None:
    dead = FakeUpstream(url="http://127.0.0.1:1")
    rig = plan(dead)

    with capture_logs() as logs:
        response = await post(rig, rig.tokens.issue("run-1"))

    assert response.status_code == 502
    assert REAL_KEY not in repr(logs)
    assert "private prompt" not in repr(logs)


async def test_an_upstream_error_status_and_body_reach_the_run_untouched(
    upstream: FakeUpstream,
) -> None:
    rig = plan(upstream)
    upstream.status = 429
    upstream.reply = b'{"error": "rate_limited"}'
    upstream.reply_headers = {"retry-after": "17"}

    response = await post(rig, rig.tokens.issue("run-1"))

    assert response.status_code == 429
    assert response.content == b'{"error": "rate_limited"}'
    assert response.headers["retry-after"] == "17"


async def test_an_sse_reply_is_streamed_as_it_arrives(upstream: FakeUpstream) -> None:
    rig = plan(upstream)
    token = rig.tokens.issue("run-1")

    async with (
        serving(rig.app) as proxy,
        httpx.AsyncClient() as http,
        http.stream(
            "POST", f"{proxy}/stream", content=BODY, headers={"x-api-key": token}
        ) as response,
    ):
        chunks = response.aiter_raw()
        with anyio.fail_after(5):
            first = await anext(chunks)
        # The upstream is still holding the rest back: this arrived before it finished.
        assert not upstream.release.is_set()
        upstream.release.set()
        with anyio.fail_after(5):
            rest = [chunk async for chunk in chunks]

    assert response.headers["content-type"].startswith("text/event-stream")
    assert first == b"event: one\ndata: 1\n\n"
    assert b"".join(rest) == b"event: two\ndata: 2\n\n"


# --- The credential, read from the Secret store ----------------------------------


@pytest.fixture
async def server(home: Path) -> AsyncIterator[ServerState]:
    state = await seed_server(home)
    yield state
    await state.close()


def stored(state: ServerState) -> tuple[StoredCredential, SqliteSecretStore]:
    store = SqliteSecretStore(MemoryKeyStore(), service="test")
    return StoredCredential(state.db, state.workspace_id, store), store


@pytest.mark.parametrize("mode", ["plan", "api_key"])
async def test_the_credential_is_the_stored_secret_in_the_workspaces_auth_mode(
    server: ServerState, mode: str
) -> None:
    source, store = stored(server)
    async with server.db.begin() as session:
        await store.set(session, server.workspace_id, MODEL_CREDENTIAL, REAL_KEY)
        await set_auth_mode(session, server.workspace_id, mode)  # type: ignore[arg-type]  # noqa: E501 (a Literal, parametrized)

    credential = await source.current()

    assert (credential.mode, credential.value) == (mode, REAL_KEY)


async def test_no_stored_credential_is_unavailable_and_says_nothing_of_a_value(
    server: ServerState,
) -> None:
    source, _ = stored(server)

    with pytest.raises(ProxyUnavailableError):
        await source.current()


async def test_a_run_gets_503_when_there_is_no_credential(
    server: ServerState, upstream: FakeUpstream
) -> None:
    source, _ = stored(server)
    rig = Rig(upstream, source)

    response = await post(rig, rig.tokens.issue("run-1"))

    assert response.status_code == 503
    assert upstream.received == []


# --- The seam with the supervisor and `pooka serve` -------------------------------


def test_each_run_gets_its_own_random_placeholder() -> None:
    tokens = PlaceholderTokens()

    first, second = tokens.issue("run-1"), tokens.issue("run-2")

    assert first != second
    assert (tokens.run_for(first), tokens.run_for(second)) == ("run-1", "run-2")


async def test_the_supervisor_revokes_the_placeholder_when_the_run_ends(
    server: ServerState, tmp_path: Path
) -> None:
    tokens = PlaceholderTokens()
    scenario = {**success(), "dump_env": True}
    supervisor = supervisor_for(server, play(tmp_path, **scenario), tokens=tokens)

    run = await supervisor.start("hello", "scribe")

    env = (server.home.root / (run.transcript or "")).read_text()
    assert "ANTHROPIC_AUTH_TOKEN" in env
    placeholder = next(
        part for part in env.replace('"', " ").split() if part.startswith("pooka-run-")
    )
    assert tokens.run_for(placeholder) is None


async def test_serve_runs_the_proxy_on_loopback_with_the_stored_credential(
    server: ServerState, upstream: FakeUpstream
) -> None:
    _, store = stored(server)
    async with server.db.begin() as session:
        await store.set(session, server.workspace_id, MODEL_CREDENTIAL, REAL_KEY)
    tokens = PlaceholderTokens()
    proxy = build_proxy_server(server, tokens, store, port=0, upstream=upstream.url)
    token = tokens.issue("run-1")

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(proxy.serve)
        with anyio.fail_after(10):
            while not proxy.started:
                await anyio.sleep(0.01)
        host, port = proxy.servers[0].sockets[0].getsockname()[:2]
        async with httpx.AsyncClient() as http:
            response = await http.post(
                f"http://{host}:{port}/v1/messages",
                content=BODY,
                headers={"authorization": f"Bearer {token}"},
            )
        proxy.should_exit = True

    assert host == "127.0.0.1"
    assert response.status_code == 200
    assert upstream.received[0].headers["x-api-key"] == REAL_KEY


def test_the_proxy_url_is_loopback_on_the_configured_port() -> None:
    config = Config.defaults(dev=True, timezone="UTC")

    assert proxy_url(config) == f"http://127.0.0.1:{config.proxy_port}"
