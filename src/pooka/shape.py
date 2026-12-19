"""The Team shape: the typed document a Team is made of (spec #55, Team shape).

The same document, written as YAML, is the import and export format, and later the
Template format. Anything not named here is refused, so a typo never becomes a setting.
"""

import re
from datetime import datetime
from typing import Annotated, Any, Literal, Self

import yaml
from croniter import croniter
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

Continuity = Literal["fresh", "resume"]

DEFAULT_COMPACTION_WINDOW = 250_000
DEFAULT_WALL_CLOCK_SECONDS = 1200
DEFAULT_TURNS = 30
DEFAULT_GRACE_SECONDS = 900

_CRON_FIELDS = 5
_HOST = re.compile(r"^(\*\.)?[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:\d+)?$")

Slug = Annotated[
    str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]*$", max_length=64)
]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ShapeError(Exception):
    """A document is not a valid Team shape. The message says where and why."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Keyed(_Strict):
    """A part of the document that carries a stable id once imported."""

    id: Slug | None = None


class Caps(_Strict):
    """What stops a runaway Run: turns, spend and wall-clock time."""

    turns: int | None = Field(default=DEFAULT_TURNS, gt=0)
    budget_usd: float | None = Field(default=None, gt=0)
    wall_clock_seconds: int = Field(default=DEFAULT_WALL_CLOCK_SECONDS, gt=0)


class Schedule(_Keyed):
    """When an Agent wakes: a cron expression or a one-shot time, never both.

    A one-shot `at` without a UTC offset is read in the Workspace's timezone.
    `skip_if_late` drops a slot that is more than `grace_seconds` past due.
    """

    cron: str | None = None
    at: datetime | None = None
    skip_if_late: bool = False
    grace_seconds: int = Field(default=DEFAULT_GRACE_SECONDS, gt=0)

    @model_validator(mode="after")
    def _one_kind_of_time(self) -> Self:
        if (self.cron is None) == (self.at is None):
            message = "a Schedule needs exactly one of `cron` and `at`"
            raise ValueError(message)
        if self.cron is not None and (
            len(self.cron.split()) != _CRON_FIELDS or not croniter.is_valid(self.cron)
        ):
            message = f"{self.cron!r} is not a five-field cron expression"
            raise ValueError(message)
        return self


class Agent(_Keyed):
    """One member of a Team."""

    name: Slug
    lead: bool = False
    instructions: Text
    model: Text
    continuity: Continuity
    shell: bool = False
    network_allowlist: list[str] = Field(default_factory=list)
    caps: Caps = Field(default_factory=Caps)
    compaction_window: int = Field(default=DEFAULT_COMPACTION_WINDOW, gt=0)
    schedules: list[Schedule] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _continuity_default(cls, data: Any) -> Any:  # noqa: ANN401 (pydantic hook)
        """A Lead resumes its session by default; everyone else starts fresh."""
        if isinstance(data, dict) and "continuity" not in data:
            return {**data, "continuity": "resume" if data.get("lead") else "fresh"}
        return data

    @model_validator(mode="after")
    def _hosts_are_hosts(self) -> Self:
        for host in self.network_allowlist:
            if not _HOST.match(host):
                message = f"network_allowlist: {host!r} is not a host name"
                raise ValueError(message)
        return self


class TeamShape(_Strict):
    """A Team: its name and its Agents, exactly one of them the Lead."""

    name: Slug
    agents: list[Agent] = Field(min_length=1)

    @model_validator(mode="after")
    def _one_lead_and_no_repeats(self) -> Self:
        leads = [agent.name for agent in self.agents if agent.lead]
        if len(leads) != 1:
            message = f"a Team needs exactly one Lead, found {len(leads)}"
            raise ValueError(message)
        names = [agent.name for agent in self.agents]
        if len(set(names)) != len(names):
            message = "two Agents share a name"
            raise ValueError(message)
        ids = [
            item.id
            for agent in self.agents
            for item in (agent, *agent.schedules)
            if item.id is not None
        ]
        if len(set(ids)) != len(ids):
            message = "an id is used twice in this document"
            raise ValueError(message)
        return self


def _describe(error: ValidationError) -> str:
    lines = []
    for problem in error.errors():
        where = ".".join(str(part) for part in problem["loc"]) or "document"
        lines.append(f"{where}: {problem['msg'].removeprefix('Value error, ')}")
    return "invalid Team shape:\n" + "\n".join(lines)


def load_shape(text: str) -> TeamShape:
    """Read a Team shape from YAML.

    Args:
        text: The YAML document.

    Returns:
        The validated shape.

    Raises:
        ShapeError: If the text is not YAML, or not a valid shape.
    """
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as error:
        message = f"not valid YAML: {error}"
        raise ShapeError(message) from error
    if not isinstance(raw, dict):
        message = "a Team shape is a YAML mapping with a name and agents"
        raise ShapeError(message)
    try:
        return TeamShape.model_validate(raw)
    except ValidationError as error:
        raise ShapeError(_describe(error)) from error


class _Dumper(yaml.SafeDumper):
    """Writes multi-line text as readable blocks."""


def _text(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _text)


def dump_shape(shape: TeamShape) -> str:
    """Write a Team shape as YAML.

    Args:
        shape: The shape to write.

    Returns:
        The YAML document, which `load_shape` reads back to an equal shape.
    """
    data = shape.model_dump(mode="json", exclude_none=True)
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True)
