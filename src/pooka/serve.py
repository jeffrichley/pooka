"""`pooka serve`: start-up, then the listeners."""

import uvicorn

from pooka.clock import Clock
from pooka.config import Config
from pooka.home import Home
from pooka.sandbox import SeatbeltProbe, sandbox_preflight
from pooka.startup import Preflight, ServerState, prepare
from pooka.web import create_app

LOOPBACK = "127.0.0.1"
"""The web API listens here and nowhere else; Tailscale Serve sits in front of it."""

PREFLIGHTS: tuple[Preflight, ...] = (sandbox_preflight(SeatbeltProbe()),)
"""Start-up steps 4 and 5, in order. The sandbox pre-flight is here; the canary joins."""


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
    state = await prepare(home, config, clock, preflights=PREFLIGHTS)
    try:
        await build_server(state, port=config.web_port).serve()
    finally:
        await state.close()
