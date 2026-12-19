"""A fake model API for the proxy tests: records what it receives, plays what it is told."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import anyio
import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import StreamingResponse

from pooka.proxy import Credential


@dataclass
class Received:
    method: str
    path: str
    query: str
    headers: dict[str, str]
    body: bytes


@dataclass
class FakeUpstream:
    """What the fake model API has seen and what it will answer."""

    received: list[Received] = field(default_factory=list)
    status: int = 200
    reply: bytes = b'{"ok": true}'
    reply_headers: dict[str, str] = field(default_factory=dict)
    first_chunk_sent: anyio.Event = field(default_factory=anyio.Event)
    release: anyio.Event = field(default_factory=anyio.Event)
    url: str = ""


def upstream_app(fake: FakeUpstream) -> FastAPI:
    app = FastAPI()

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    async def answer(request: Request, path: str) -> Response:
        fake.received.append(
            Received(
                request.method,
                request.url.path,
                request.url.query,
                dict(request.headers),
                await request.body(),
            )
        )
        if path == "stream":

            async def events() -> AsyncIterator[bytes]:
                yield b"event: one\ndata: 1\n\n"
                fake.first_chunk_sent.set()
                await fake.release.wait()
                yield b"event: two\ndata: 2\n\n"

            return StreamingResponse(events(), media_type="text/event-stream")
        return Response(
            fake.reply,
            status_code=fake.status,
            media_type="application/json",
            headers=fake.reply_headers,
        )

    return app


@asynccontextmanager
async def serving(app: FastAPI) -> AsyncIterator[str]:
    """Run an app on a free loopback port and yield its base URL."""
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None)
    )
    async with anyio.create_task_group() as tasks:
        tasks.start_soon(server.serve)
        with anyio.fail_after(10):
            while not server.started:
                await anyio.sleep(0.01)
        host, port = server.servers[0].sockets[0].getsockname()[:2]
        try:
            yield f"http://{host}:{port}"
        finally:
            server.should_exit = True


class FixedCredential:
    """A `CredentialSource` that always answers the same."""

    def __init__(self, credential: Credential) -> None:
        self._credential = credential

    async def current(self) -> Credential:
        return self._credential
