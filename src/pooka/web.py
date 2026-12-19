"""The web API. JSON only until S2."""

from fastapi import FastAPI

from pooka.core.workspace import get_workspace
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
        """Report up, migrated, Runs and the auth mode. Needs no sign-in."""
        async with state.db.begin() as session:
            workspace = await get_workspace(session, state.workspace_id)
        return state.health().model_copy(update={"auth_mode": workspace.auth_mode})

    return web
