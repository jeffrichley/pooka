"""The web API. JSON only until S2."""

from fastapi import FastAPI

from pooka.startup import Health, ServerState


def create_app(state: ServerState) -> FastAPI:
    """Build the web API for a started server.

    Args:
        state: The server's state, which the routes read.

    Returns:
        The FastAPI app.
    """
    web = FastAPI(title="Pooka")

    @web.get("/api/health")
    async def health() -> Health:
        """Report up, migrated, and whether Runs are allowed. Needs no sign-in."""
        return state.health()

    return web
