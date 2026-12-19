"""The key-injecting proxy: how a Run reaches the model without holding a credential.

A Run's `ANTHROPIC_BASE_URL` points here and its `ANTHROPIC_AUTH_TOKEN` is a placeholder
token that `PlaceholderTokens` issued for that Run alone. For each request the proxy:

1. finds the Run from the placeholder (`Authorization: Bearer` or `x-api-key`) and
   refuses an unknown or revoked one without calling upstream;
2. drops the Run's own auth and adds the real credential, read from the Secret store at
   request time: `x-api-key` for an API key, or `Authorization: Bearer` plus the
   `oauth-2025-04-20` beta for a plan token (the form S0 found works);
3. forwards the request and streams the response back as it arrives, so SSE works.

Request bodies go to a `RequestObserver` (the canary judge, #85) and nowhere else: no
body, header or credential is ever logged.
"""

import secrets
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Protocol

import httpx
import structlog
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.exc import SQLAlchemyError

from pooka.core.secrets import (
    SecretNotFoundError,
    SecretStore,
    SecretUnreadableError,
)
from pooka.core.workspace import AuthMode, WorkspaceNotFoundError, require_workspace
from pooka.db.engine import Database
from pooka.keystore import KeyStoreError

MODEL_CREDENTIAL = "model-credential"
"""The name of the Secret that holds the Workspace's model credential."""

DEFAULT_UPSTREAM = "https://api.anthropic.com"
OAUTH_BETA = "oauth-2025-04-20"

_STREAM_TIMEOUT = httpx.Timeout(300.0, connect=10.0)
_HOP_BY_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
    }
)
_AUTH = frozenset({"authorization", "x-api-key"})
_BEARER = "bearer "
_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
_REDACTED = "<CRED>"

log = structlog.get_logger()

RequestObserver = Callable[[str, bytes], None]
"""Called with each proxied request's Run id and body, before it goes upstream."""

ReplyObserver = Callable[[str, int], None]
"""Called with a Run id and the status of each reply the model API gave it. The
proxy's own refusals are not upstream replies and are never reported."""


class ProxyUnavailableError(Exception):
    """The proxy has no credential it can use."""


@dataclass(frozen=True)
class Credential:
    """The real model credential and how to present it."""

    mode: AuthMode
    value: str = field(repr=False)


class CredentialSource(Protocol):
    """Where the proxy gets the real credential, at request time."""

    async def current(self) -> Credential:
        """Read the Workspace's credential.

        Returns:
            The credential and its auth mode.

        Raises:
            ProxyUnavailableError: If there is no credential to use.
        """
        ...


class StoredCredential:
    """The Workspace's auth mode and its `model-credential` Secret."""

    def __init__(self, db: Database, workspace_id: str, store: SecretStore) -> None:
        """Wire the source.

        Args:
            db: The database holding the Workspace and its Secrets.
            workspace_id: The Workspace whose credential it is.
            store: The Secret store.
        """
        self._db = db
        self._workspace_id = workspace_id
        self._store = store

    async def current(self) -> Credential:
        """Read the Workspace's credential.

        Returns:
            The credential and its auth mode.

        Raises:
            ProxyUnavailableError: If it is unset, unreadable or the store fails.
        """
        try:
            async with self._db.begin() as session:
                workspace = await require_workspace(session, self._workspace_id)
                value = await self._store.get(
                    session, self._workspace_id, MODEL_CREDENTIAL
                )
        except (
            WorkspaceNotFoundError,
            SecretNotFoundError,
            SecretUnreadableError,
            KeyStoreError,
            SQLAlchemyError,
        ) as error:
            message = f"no usable model credential ({type(error).__name__})"
            raise ProxyUnavailableError(message) from None
        return Credential(mode=workspace.auth_mode, value=value)


class PlaceholderTokens:
    """Each live Run's placeholder token. This is the proxy's `RunTokens`."""

    def __init__(self) -> None:
        """Start with no live Runs."""
        self._run_by_token: dict[str, str] = {}
        self._token_by_run: dict[str, str] = {}

    def issue(self, run_id: str) -> str:
        """Make a fresh, random placeholder token for a Run.

        Args:
            run_id: The Run it belongs to.

        Returns:
            The token the worker authenticates to the proxy with.
        """
        self.revoke(run_id)
        token = f"pooka-run-{secrets.token_urlsafe(32)}"
        self._run_by_token[token] = run_id
        self._token_by_run[run_id] = token
        return token

    def revoke(self, run_id: str) -> None:
        """End a Run's token.

        Args:
            run_id: The Run it belonged to.
        """
        token = self._token_by_run.pop(run_id, None)
        if token is not None:
            self._run_by_token.pop(token, None)

    def run_for(self, token: str) -> str | None:
        """Find the Run a live token belongs to.

        Args:
            token: A placeholder token.

        Returns:
            The Run's id, or `None` for an unknown or revoked token.
        """
        return self._run_by_token.get(token)


def _placeholder(headers: Mapping[str, str]) -> str | None:
    authorization = headers.get("authorization", "")
    if authorization.lower().startswith(_BEARER):
        return authorization[len(_BEARER) :].strip()
    return headers.get("x-api-key")


def _with_oauth_beta(existing: str | None) -> str:
    betas = [b.strip() for b in (existing or "").split(",") if b.strip()]
    if OAUTH_BETA not in betas:
        betas.append(OAUTH_BETA)
    return ",".join(betas)


def upstream_headers(
    incoming: Mapping[str, str], credential: Credential
) -> dict[str, str]:
    """Build the headers to send upstream: the Run's own, minus its auth, plus ours.

    Args:
        incoming: The Run's request headers.
        credential: The real credential.

    Returns:
        The upstream headers.
    """
    kept = {
        name: value
        for name, value in incoming.items()
        if name.lower() not in _HOP_BY_HOP and name.lower() not in _AUTH
    }
    if credential.mode == "plan":
        beta = next((n for n in kept if n.lower() == "anthropic-beta"), None)
        merged = _with_oauth_beta(kept.pop(beta) if beta else None)
        kept["anthropic-beta"] = merged
        kept["authorization"] = f"Bearer {credential.value}"
    else:
        kept["x-api-key"] = credential.value
    return kept


def _scrub(value: object, credential: str | None) -> object:
    if credential and isinstance(value, str):
        return value.replace(credential, _REDACTED)
    return value


def _record(event: str, credential: str | None = None, **fields: object) -> None:
    """Log one proxy line: ids, path, status and sizes only, never a body."""
    log.info(event, **{k: _scrub(v, credential) for k, v in fields.items()})


def _refuse(status: int, reason: str) -> Response:
    return JSONResponse({"error": reason}, status_code=status)


def create_proxy_app(  # noqa: PLR0913 (the seams the proxy is wired from)
    *,
    tokens: PlaceholderTokens,
    credentials: CredentialSource,
    observer: RequestObserver | None = None,
    reply_observer: ReplyObserver | None = None,
    upstream: str = DEFAULT_UPSTREAM,
    client: httpx.AsyncClient | None = None,
) -> FastAPI:
    """Build the proxy app.

    Args:
        tokens: The live Runs' placeholder tokens.
        credentials: Where the real credential comes from.
        observer: Sees each request's Run id and body (the canary judge).
        reply_observer: Sees each upstream reply's Run id and status, nothing else.
        upstream: The model API's base URL.
        client: The HTTP client for upstream. Default: one on `upstream`.

    Returns:
        The FastAPI app.
    """
    http = client or httpx.AsyncClient(base_url=upstream, timeout=_STREAM_TIMEOUT)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await http.aclose()

    proxy = FastAPI(title="Pooka proxy", lifespan=lifespan)

    @proxy.api_route("/{path:path}", methods=_METHODS)
    async def forward(request: Request) -> Response:
        """Authenticate by placeholder, inject the credential, stream the reply."""
        path = request.url.path
        placeholder = _placeholder(request.headers)
        run_id = tokens.run_for(placeholder) if placeholder else None
        if run_id is None:
            _record("proxy.refused", method=request.method, path=path)
            return _refuse(401, "unknown or expired placeholder")
        body = await request.body()
        if observer is not None:
            observer(run_id, body)
        try:
            credential = await credentials.current()
        except ProxyUnavailableError as error:
            _record("proxy.unavailable", run_id=run_id, path=path, error=str(error))
            return _refuse(503, "no model credential")
        target = path + (f"?{request.url.query}" if request.url.query else "")
        outgoing = http.build_request(
            request.method,
            target,
            headers=upstream_headers(request.headers, credential),
            content=body,
        )
        try:
            reply = await http.send(outgoing, stream=True)
        except httpx.HTTPError as error:
            _record(
                "proxy.upstream_failed",
                credential.value,
                run_id=run_id,
                method=request.method,
                path=path,
                error=type(error).__name__,
            )
            return _refuse(502, "upstream unreachable")

        async def relay() -> AsyncIterator[bytes]:
            sent = 0
            try:
                async for chunk in reply.aiter_raw():
                    sent += len(chunk)
                    yield chunk
            finally:
                await reply.aclose()
                _record(
                    "proxy.request",
                    credential.value,
                    run_id=run_id,
                    method=request.method,
                    path=path,
                    status=reply.status_code,
                    req_bytes=len(body),
                    resp_bytes=sent,
                )

        if reply_observer is not None:
            reply_observer(run_id, reply.status_code)
        headers = {
            name: value
            for name, value in reply.headers.items()
            if name.lower() not in _HOP_BY_HOP
        }
        headers["x-accel-buffering"] = "no"
        return StreamingResponse(
            relay(), status_code=reply.status_code, headers=headers
        )

    return proxy
