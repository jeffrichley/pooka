"""`pooka serve`: start-up, then the listeners."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager

import anyio
import uvicorn

from pooka.canary import canary_preflight
from pooka.clock import Clock
from pooka.config import Config
from pooka.core.secrets import SecretStore, SqliteSecretStore
from pooka.home import Home
from pooka.keystore import KeychainKeyStore, keychain_service
from pooka.proxy import (
    DEFAULT_UPSTREAM,
    PlaceholderTokens,
    RequestObserver,
    StoredCredential,
    create_proxy_app,
)
from pooka.sandbox import SeatbeltProbe, sandbox_preflight
from pooka.scheduler import Scheduler
from pooka.startup import (
    CHECKS_RUNNING,
    Preflight,
    ServerState,
    prepare,
    run_preflights,
)
from pooka.supervisor import RunSupervisor
from pooka.web import create_app

LOOPBACK = "127.0.0.1"
"""The web API listens here and nowhere else; Tailscale Serve sits in front of it."""

PREFLIGHTS: tuple[Preflight, ...] = (
    sandbox_preflight(SeatbeltProbe()),
    canary_preflight(),
)
"""Start-up steps 4 and 5, in order: the sandbox pre-flight, then the canary."""


def build_server(state: ServerState, *, port: int) -> uvicorn.Server:
    """Build the HTTP server on loopback.

    Args:
        state: The started server's state.
        port: The port to listen on.

    Returns:
        A uvicorn server, not yet running.
    """
    return uvicorn.Server(
        uvicorn.Config(create_app(state), host=LOOPBACK, port=port, log_config=None)
    )


class _ProxyServer(uvicorn.Server):
    """The proxy's server. The web server owns the signals; this one follows it."""

    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


def proxy_url(config: Config) -> str:
    """Name the proxy's URL, which every Run's worker is handed.

    Args:
        config: The install's settings.

    Returns:
        The loopback URL of the key-injecting proxy.
    """
    return f"http://{LOOPBACK}:{config.proxy_port}"


def build_proxy_server(  # noqa: PLR0913 (the proxy's seams, wired by `serve`)
    state: ServerState,
    tokens: PlaceholderTokens,
    store: SecretStore,
    *,
    port: int,
    observer: RequestObserver | None = None,
    upstream: str = DEFAULT_UPSTREAM,
) -> uvicorn.Server:
    """Build the key-injecting proxy's server on loopback.

    Args:
        state: The started server's state.
        tokens: The live Runs' placeholder tokens, shared with the supervisor.
        store: The Secret store holding the model credential.
        port: The port to listen on.
        observer: Sees each request's Run id and body (the canary judge).
        upstream: The model API's base URL.

    Returns:
        A uvicorn server, not yet running.
    """
    app = create_proxy_app(
        tokens=tokens,
        credentials=StoredCredential(state.db, state.workspace_id, store),
        observer=observer,
        upstream=upstream,
    )
    return _ProxyServer(uvicorn.Config(app, host=LOOPBACK, port=port, log_config=None))


async def serve(home: Home, config: Config, clock: Clock) -> None:
    """Start up and serve until stopped.

    Args:
        home: The install's home.
        config: Its settings.
        clock: The clock.

    Raises:
        AlreadyServingError: If another `pooka serve` holds the home.
        DatabaseNewerError: If the database is newer than this code.
    """
    state = await prepare(home, config, clock)
    state.runs.refuse(CHECKS_RUNNING)
    store = SqliteSecretStore(
        KeychainKeyStore(), service=keychain_service(config.install_name, home)
    )
    tokens = PlaceholderTokens()
    proxy = build_proxy_server(state, tokens, store, port=config.proxy_port)
    scheduler = Scheduler(
        db=state.db,
        workspace_id=state.workspace_id,
        clock=clock,
        supervisor=RunSupervisor(
            db=state.db,
            home=home,
            workspace_id=state.workspace_id,
            gate=state.runs,
            clock=clock,
            tokens=tokens,
            proxy_url=proxy_url(config),
        ),
        gate=state.runs,
        max_concurrent_runs=config.max_concurrent_runs,
    )
    stop = asyncio.Event()
    try:
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(proxy.serve)
            tasks.start_soon(scheduler.serve, stop)
            checks = asyncio.create_task(run_preflights(state, PREFLIGHTS))
            await build_server(state, port=config.web_port).serve()
            checks.cancel()
            await asyncio.gather(checks, return_exceptions=True)
            stop.set()
            await scheduler.shutdown()
            proxy.should_exit = True
    finally:
        await state.close()
