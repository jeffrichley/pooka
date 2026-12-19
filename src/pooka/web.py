"""The web API. JSON only until S2."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request

from pooka.core.person import Person, SubjectRefusedError, sign_in
from pooka.core.team import TeamSummary, list_teams
from pooka.core.workspace import get_workspace
from pooka.identity import Verifier, verifier_for
from pooka.startup import Health, ServerState


def create_app(state: ServerState, verifier: Verifier | None = None) -> FastAPI:
    """Build the web API for a started server.

    Args:
        state: The server's state, which the routes read.
        verifier: Turns a request into a subject. Default: the adapter the install's
            config names.

    Returns:
        The FastAPI app.
    """
    web = FastAPI(title="Pooka")
    identity = verifier or verifier_for(state.config)

    async def current_person(request: Request) -> Person:
        """Sign the request in. Every route but health takes its Workspace from this."""
        subject = identity.subject(request.headers)
        if subject is None:
            raise HTTPException(status_code=401, detail="no identity")
        try:
            async with state.db.begin() as session:
                return await sign_in(session, state.workspace_id, subject)
        except SubjectRefusedError as error:
            raise HTTPException(status_code=403, detail="not this Person") from error

    signed_in = Annotated[Person, Depends(current_person)]

    @web.get("/api/health")
    async def health() -> Health:
        """Report up, migrated, Runs and the auth mode. Needs no sign-in."""
        async with state.db.begin() as session:
            workspace = await get_workspace(session, state.workspace_id)
        return state.health().model_copy(update={"auth_mode": workspace.auth_mode})

    @web.get("/api/me")
    async def me(person: signed_in) -> Person:
        """Show the bound Person."""
        return person

    @web.get("/api/teams")
    async def teams(person: signed_in) -> list[TeamSummary]:
        """List the bound Workspace's Teams."""
        async with state.db.begin() as session:
            return await list_teams(session, person.workspace_id)

    return web
