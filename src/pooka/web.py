"""The web API. JSON only until S2."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request

from pooka.core.person import Person, SubjectRefusedError, sign_in
from pooka.core.run import (
    DEFAULT_LIST_LIMIT,
    Run,
    RunNotFoundError,
    list_runs,
    require_run,
)
from pooka.core.team import TeamNotFoundError, TeamSummary, list_teams
from pooka.core.workspace import require_workspace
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
            workspace = await require_workspace(session, state.workspace_id)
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

    web.include_router(_runs_router(state, signed_in))

    return web


def _runs_router(
    state: ServerState,
    signed_in: Any,  # noqa: ANN401 (an `Annotated[Person, Depends(...)]` alias)
) -> APIRouter:
    """The Run routes, which take the signed-in Person from `create_app`."""
    router = APIRouter()

    @router.get("/api/teams/{team}/runs")
    async def team_runs(
        team: str, person: signed_in, limit: int = DEFAULT_LIST_LIMIT
    ) -> list[Run]:
        """List a Team's Runs, newest first."""
        try:
            async with state.db.begin() as session:
                return await list_runs(
                    session, person.workspace_id, team=team, limit=limit
                )
        except TeamNotFoundError as error:
            raise HTTPException(status_code=404, detail="no such Team") from error

    @router.get("/api/runs/{run}")
    async def one_run(run: str, person: signed_in) -> Run:
        """Show one Run of the bound Workspace."""
        try:
            async with state.db.begin() as session:
                return await require_run(session, person.workspace_id, run)
        except RunNotFoundError as error:
            raise HTTPException(status_code=404, detail="no such Run") from error

    return router
