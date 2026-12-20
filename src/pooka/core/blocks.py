"""Blocks: the content a Tool pack, Decision, Record or Page shows (spec #56).

A Block is one piece of content of a kind from a fixed set, and the web app draws each
kind itself. The schema is defined once here, and the web app's TypeScript types are
generated from it through the OpenAPI document.

Block text comes from Agents and packs, so it is untrusted. The core validates Blocks when
they are written, so an invalid Block is never stored; the client then draws what is
stored without ever fetching or running anything the content names.

There is no version field. The schema only grows: a new kind, or a new optional field.
A client that meets a kind it doesn't know shows a placeholder card.
"""

from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    field_validator,
)

ALLOWED_LINK_SCHEMES = frozenset({"http", "https"})
"""The only URL schemes a link may use. `javascript:`, `data:` and the rest fail."""

ASSET_PATH_PREFIX = "/api/assets/"
"""Where Pooka serves its own files from: the only path an image may name."""

IMAGE_DATA_PREFIX = "data:image/"

BlockId = Annotated[str, Field(min_length=1)]


class BlocksInvalidError(Exception):
    """Content that isn't a valid list of Blocks."""


class _Block(BaseModel):
    """What every Block has: an id, so a Decision's buttons can say which Block they are."""

    model_config = ConfigDict(extra="forbid")

    id: BlockId


class MarkdownBlock(_Block):
    """GitHub-flavoured markdown. The client drops raw HTML and images."""

    type: Literal["markdown"]
    text: str


class KeyValueItem(BaseModel):
    """One row of a key-value Block."""

    model_config = ConfigDict(extra="forbid")

    key: str
    value: str


class KeyValueBlock(_Block):
    """A list of labelled facts."""

    type: Literal["key_value"]
    items: list[KeyValueItem]


class LinkBlock(_Block):
    """A link: a label and a web address the client shows the domain of."""

    type: Literal["link"]
    label: str
    url: str

    @field_validator("url")
    @classmethod
    def _web_address(cls, url: str) -> str:
        """Accept only an `http:` or `https:` address that names a host."""
        parts = urlsplit(url)
        if parts.scheme.lower() not in ALLOWED_LINK_SCHEMES or not parts.hostname:
            raise ValueError("a link must be an http: or https: address")
        return url


class TableBlock(_Block):
    """A grid of text cells. A wide or long table scrolls inside its card."""

    type: Literal["table"]
    columns: list[str]
    rows: list[list[str]]
    caption: str | None = None


class DiffBlock(_Block):
    """A change to one file, as a unified diff the client draws line by line."""

    type: Literal["diff"]
    path: str
    patch: str


class ImageBlock(_Block):
    """A picture that can only come from Pooka itself.

    `src` is a Pooka asset path or an inline `data:image/...` URI, so content from an
    Agent can never make the browser fetch from anywhere else.
    """

    type: Literal["image"]
    src: str
    alt: str
    width: Annotated[int, Field(gt=0)] | None = None
    height: Annotated[int, Field(gt=0)] | None = None

    @field_validator("src")
    @classmethod
    def _from_pooka(cls, src: str) -> str:
        """Accept only a Pooka asset path or a `data:image/` URI."""
        if src.lower().startswith(IMAGE_DATA_PREFIX):
            return src
        segments = src.split("/")
        if (
            src.startswith(ASSET_PATH_PREFIX)
            and len(src) > len(ASSET_PATH_PREFIX)
            and ".." not in segments
            and not any(char in src for char in "\\?#%")
            and src.isprintable()
        ):
            return src
        raise ValueError(
            f"an image must come from {ASSET_PATH_PREFIX}... or be a data:image/ URI"
        )


ButtonStyle = Literal["primary", "secondary", "destructive"]


class ButtonItem(BaseModel):
    """One button: what it says, the action it reports when pressed, and how it looks."""

    model_config = ConfigDict(extra="forbid")

    label: str
    action: str
    style: ButtonStyle


class ButtonsBlock(_Block):
    """A row of buttons. Pressing one reports `{block_id, action}`."""

    type: Literal["buttons"]
    buttons: list[ButtonItem]


type Block = Annotated[
    MarkdownBlock
    | KeyValueBlock
    | TableBlock
    | DiffBlock
    | LinkBlock
    | ImageBlock
    | ButtonsBlock,
    Field(discriminator="type"),
]
"""Any Block, told apart by `type`."""

_BLOCKS: TypeAdapter[list[Block]] = TypeAdapter(list[Block])


def require_blocks(raw: object) -> list[Block]:
    """Check content against the Block schema, as the core does when it is written.

    Args:
        raw: Content as decoded JSON: a list of Block objects.

    Returns:
        The Blocks.

    Raises:
        BlocksInvalidError: The content isn't a valid list of Blocks, so nothing may
            be stored.
    """
    try:
        return _BLOCKS.validate_python(raw)
    except ValidationError as error:
        raise BlocksInvalidError(str(error)) from error


def dump_blocks(blocks: list[Block]) -> list[dict[str, Any]]:
    """Turn Blocks into the JSON-ready form they are stored and sent in."""
    dumped: list[dict[str, Any]] = _BLOCKS.dump_python(blocks, mode="json")
    return dumped


def block_schemas() -> dict[str, dict[str, Any]]:
    """The Block schemas, named for `components.schemas` in the OpenAPI document.

    No route takes or returns a Block yet, so FastAPI would leave them out. The server
    adds these so the web app's generated types include every Block kind.
    """
    schema = TypeAdapter(Block).json_schema(
        ref_template="#/components/schemas/{model}", mode="validation"
    )
    schemas = dict(schema.pop("$defs", {}))
    schemas["Block"] = schema
    return schemas
