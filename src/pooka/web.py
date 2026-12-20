"""The web server: the JSON API, and the built web app at `/`."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any

import anyio.to_thread
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response

from pooka.core.blocks import block_schemas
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
from pooka.install_runs import read_transcript_events
from pooka.spa import CSP, WEB_DIST, mount_app
from pooka.startup import Health, ServerState
from pooka.transcript_view import TranscriptEvent


def create_app(
    state: ServerState,
    verifier: Verifier | None = None,
    app_dist: Path = WEB_DIST,
) -> FastAPI:
    """Build the web server for a started server: the JSON API, and the web app.

    Args:
        state: The server's state, which the routes read.
        verifier: Turns a request into a subject. Default: the adapter the install's
            config names.
        app_dist: The built web app's folder. With no build there, the log says so
            and only the API is served.

    Returns:
        The FastAPI app.
    """
    web = FastAPI(title="Pooka")

    @web.middleware("http")
    async def no_framing_of_the_api(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """No page may frame an API response."""
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Content-Security-Policy"] = CSP
        return response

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
    _publish_block_schemas(web)
    mount_app(web, app_dist)

    return web


def _publish_block_schemas(web: FastAPI) -> None:
    """Put every Block kind in the OpenAPI document, so the web app's types have them."""
    fastapi_openapi = web.openapi

    def openapi() -> dict[str, Any]:
        if web.openapi_schema is None:
            document = fastapi_openapi()
            document.setdefault("components", {}).setdefault("schemas", {}).update(
                block_schemas()
            )
        return web.openapi_schema or {}

    web.openapi = openapi  # type: ignore[method-assign]  # FastAPI's documented hook for a custom schema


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

    @router.get("/api/runs/{run}/transcript")
    async def run_transcript(run: str, person: signed_in) -> list[TranscriptEvent]:
        """Show one Run's transcript as `pooka runs show` briefs it, as events."""
        try:
            async with state.db.begin() as session:
                found = await require_run(session, person.workspace_id, run)
        except RunNotFoundError as error:
            raise HTTPException(status_code=404, detail="no such Run") from error
        return await anyio.to_thread.run_sync(read_transcript_events, state.home, found)

    return router
