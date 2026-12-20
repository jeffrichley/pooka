"""The web server serves the built web app, and the API stays the API."""

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from structlog.testing import capture_logs

from helpers import FakeClock
from pooka.config import Config
from pooka.home import Home
from pooka.init import init_home
from pooka.startup import ServerState, prepare
from pooka.web import create_app

pytestmark = pytest.mark.anyio

INDEX = "<!doctype html><title>Pooka</title>"


@pytest.fixture
async def state(home: Path) -> AsyncIterator[ServerState]:
    installed = Home(home)
    config = Config.defaults(dev=True, timezone="UTC")
    init_home(installed, config)
    started = await prepare(installed, config, FakeClock())
    yield started
    await started.close()


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    built = tmp_path / "web_dist"
    (built / "assets").mkdir(parents=True)
    (built / "index.html").write_text(INDEX)
    (built / "assets" / "app.js").write_text("console.log(1)")
    return built


def client(state: ServerState, dist: Path) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(state, app_dist=dist)),
        base_url="http://test",
    )


async def test_the_app_is_served_at_the_root(state: ServerState, dist: Path) -> None:
    async with client(state, dist) as http:
        response = await http.get("/")

    assert response.status_code == 200
    assert response.text == INDEX
    assert response.headers["content-type"].startswith("text/html")


async def test_a_deep_link_gets_the_app_so_a_reload_works(
    state: ServerState, dist: Path
) -> None:
    async with client(state, dist) as http:
        response = await http.get("/teams/hello/runs/abc")

    assert response.status_code == 200
    assert response.text == INDEX


async def test_a_file_of_the_build_is_served_as_itself(
    state: ServerState, dist: Path
) -> None:
    async with client(state, dist) as http:
        response = await http.get("/assets/app.js")

    assert response.text == "console.log(1)"


async def test_the_api_still_answers_its_own_routes(
    state: ServerState, dist: Path
) -> None:
    async with client(state, dist) as http:
        response = await http.get("/api/health")

    assert response.json()["up"] is True


@pytest.mark.parametrize("path", ["/api/nowhere", "/api/teams/x/y/z", "/api"])
async def test_an_api_path_no_route_answers_is_a_404_not_the_app(
    state: ServerState, dist: Path, path: str
) -> None:
    async with client(state, dist) as http:
        response = await http.get(path)

    assert response.status_code == 404
    assert INDEX not in response.text


async def test_the_app_never_serves_a_file_outside_the_build(
    state: ServerState, dist: Path
) -> None:
    (dist.parent / "secret.txt").write_text("secret")

    async with client(state, dist) as http:
        response = await http.get("/%2e%2e/secret.txt")

    assert response.text == INDEX


NO_FRAMING = (
    "default-src 'self'; img-src 'self' data:; connect-src 'self'; "
    "script-src 'self'; style-src 'self'; frame-ancestors 'none'"
)
GALLERY_FRAMING = NO_FRAMING.replace("frame-ancestors 'none'", "frame-ancestors 'self'")


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/index.html",
        "/some/deep/link",
        "/settings",
        "/gallery/other",
        "/api/health",
    ],
)
async def test_nothing_but_the_gallery_may_be_framed(
    state: ServerState, dist: Path, path: str
) -> None:
    async with client(state, dist) as http:
        response = await http.get(path)

    assert response.headers["content-security-policy"] == NO_FRAMING


@pytest.mark.parametrize("path", ["/gallery", "/gallery?frame"])
async def test_the_gallery_may_be_framed_by_pookas_own_pages(
    state: ServerState, dist: Path, path: str
) -> None:
    async with client(state, dist) as http:
        response = await http.get(path)

    assert response.headers["content-security-policy"] == GALLERY_FRAMING


async def test_an_api_error_may_not_be_framed_either(
    state: ServerState, dist: Path
) -> None:
    async with client(state, dist) as http:
        response = await http.get("/api/nowhere")

    assert response.status_code == 404
    assert response.headers["content-security-policy"] == NO_FRAMING


async def test_with_no_build_the_api_is_served_alone_and_the_log_says_so(
    state: ServerState, tmp_path: Path
) -> None:
    with capture_logs() as logs:
        async with client(state, tmp_path / "no_such_build") as http:
            health = await http.get("/api/health")
            root = await http.get("/")

    assert health.status_code == 200
    assert root.status_code == 404
    assert [entry["event"] for entry in logs if entry["log_level"] == "error"] == [
        "web.build_missing"
    ]
