"""Blocks validate when the core takes them, and the OpenAPI document carries them."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from helpers import FakeClock
from pooka.config import Config
from pooka.core.blocks import BlocksInvalidError, dump_blocks, require_blocks
from pooka.home import Home
from pooka.init import init_home
from pooka.startup import ServerState, prepare
from pooka.web import create_app

MARKDOWN = {"id": "b1", "type": "markdown", "text": "# Hi\n\n- one\n- two"}
KEY_VALUE = {
    "id": "b2",
    "type": "key_value",
    "items": [{"key": "Team", "value": "hello"}, {"key": "Cost", "value": "$0.04"}],
}
LINK = {"id": "b3", "type": "link", "label": "Docs", "url": "https://example.com/a?b=1"}


@pytest.mark.parametrize("block", [MARKDOWN, KEY_VALUE, LINK], ids=lambda b: b["type"])
def test_each_kind_validates_and_round_trips(block: dict[str, Any]) -> None:
    blocks = require_blocks([block])

    assert dump_blocks(blocks) == [block]


def test_empty_content_is_valid() -> None:
    assert require_blocks([]) == []
    assert dump_blocks(require_blocks([{**KEY_VALUE, "items": []}])) == [
        {**KEY_VALUE, "items": []}
    ]


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "JavaScript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "file:///etc/passwd",
        "ftp://example.com/x",
        "//example.com/x",
        "/relative/path",
        "https://",
        "",
    ],
)
def test_a_link_that_is_not_an_http_address_fails(url: str) -> None:
    with pytest.raises(BlocksInvalidError):
        require_blocks([{**LINK, "url": url}])


@pytest.mark.parametrize("url", ["http://example.com", "HTTPS://Example.com/x"])
def test_http_and_https_links_validate(url: str) -> None:
    assert require_blocks([{**LINK, "url": url}])[0].type == "link"


@pytest.mark.parametrize(
    "block",
    [
        {**MARKDOWN, "id": ""},
        {"type": "markdown", "text": "no id"},
        {**MARKDOWN, "type": "table"},
        {"id": "b9", "text": "no type"},
        {**KEY_VALUE, "items": [{"key": "only a key"}]},
        {**MARKDOWN, "surprise": 1},
    ],
    ids=["empty id", "no id", "unknown kind", "no type", "bad item", "extra field"],
)
def test_an_invalid_block_is_refused_so_it_is_never_stored(
    block: dict[str, Any],
) -> None:
    with pytest.raises(BlocksInvalidError):
        require_blocks([MARKDOWN, block])


def test_content_that_is_not_a_list_is_refused() -> None:
    with pytest.raises(BlocksInvalidError):
        require_blocks(MARKDOWN)


@pytest.fixture
async def state(home: Path) -> AsyncIterator[ServerState]:
    installed = Home(home)
    config = Config.defaults(dev=True, timezone="UTC")
    init_home(installed, config)
    started = await prepare(installed, config, FakeClock())
    yield started
    await started.close()


@pytest.mark.anyio
async def test_the_openapi_document_has_every_block_kind_on_type(
    state: ServerState, tmp_path: Path
) -> None:
    app = create_app(state, app_dist=tmp_path / "no_build")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as http:
        document = (await http.get("/openapi.json")).json()

    block = document["components"]["schemas"]["Block"]
    assert block["discriminator"]["propertyName"] == "type"
    assert set(block["discriminator"]["mapping"]) == {"markdown", "key_value", "link"}
    for kind in block["discriminator"]["mapping"].values():
        name = kind.rsplit("/", 1)[-1]
        assert "id" in document["components"]["schemas"][name]["required"]
    assert "/api/health" in document["paths"]
