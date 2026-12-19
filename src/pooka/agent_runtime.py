"""The `AgentRuntime` seam: the model runtime behind the worker (spec #55).

The worker talks to an `AgentRuntime`, which yields the worker's own small events.
`ClaudeSdkRuntime` is the one adapter: it drives the pinned Claude Agent SDK and turns
its messages, errors and rate-limit signals into those events. Nothing outside this
module imports the SDK, and tests drive the adapter with a fake client, never the model.
"""

import dataclasses
import json
import sys
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, Protocol, cast

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    CLINotFoundError,
    RateLimitEvent,
    ResultError,
    ResultMessage,
    SystemMessage,
    UserMessage,
)

from pooka.run_contract import Outcome, RunSpec, Usage
from pooka.run_options import derive_options

_CAPPED_SUBTYPES = frozenset({"error_max_turns", "error_max_budget_usd"})
_CAPPED_REASONS = frozenset({"max_turns", "max_budget_usd"})
_RATE_LIMITED = 429
_ERROR_LIMIT = 500


@dataclass(frozen=True)
class Started:
    """The session exists."""

    session_id: str | None


@dataclass(frozen=True)
class Transcript:
    """One message of the session, as plain JSON-able data."""

    role: Literal["assistant", "user", "system"]
    data: dict[str, Any]


@dataclass(frozen=True)
class Compacted:
    """The runtime compacted the session's context once."""


@dataclass(frozen=True)
class Finished:
    """How the session ended. Always the last event."""

    outcome: Outcome
    turns: int = 0
    usage: Usage = dataclasses.field(default_factory=Usage)
    cost_usd: float = 0.0
    session_id: str | None = None
    reset_at: datetime | None = None
    """For `rate-limited`: when the limit lifts, if the runtime said."""
    error: str | None = None


RuntimeEvent = Started | Transcript | Compacted | Finished


class RuntimeUnavailableError(Exception):
    """The runtime cannot start at all on this machine, so the Run is refused."""


class AgentRuntime(Protocol):
    """Runs one Agent session and reports it as events."""

    def run(self, spec: RunSpec, prompt: str) -> AsyncIterator[RuntimeEvent]:
        """Run the session.

        Args:
            spec: The Run's spec.
            prompt: What the Agent is woken with.

        Returns:
            The events, ending with exactly one `Finished` unless it raises.
        """
        ...

    async def interrupt(self) -> None:
        """Ask the running turn to stop. The stream then ends with its events."""
        ...


def _plain(value: Any) -> Any:  # noqa: ANN401 (any message part)
    """Make a message part JSON-able."""
    return json.loads(json.dumps(value, default=_describe))


def _describe(value: object) -> Any:  # noqa: ANN401 (json default hook)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    return str(value)


def _text(value: object, limit: int = _ERROR_LIMIT) -> str:
    return str(value)[:limit]


def _usage_of(raw: dict[str, Any] | None) -> Usage:
    raw = raw or {}
    return Usage(
        input_tokens=int(raw.get("input_tokens") or 0),
        output_tokens=int(raw.get("output_tokens") or 0),
        cache_read_tokens=int(raw.get("cache_read_input_tokens") or 0),
        cache_creation_tokens=int(raw.get("cache_creation_input_tokens") or 0),
    )


@dataclass(frozen=True)
class _Ended:
    """How a result, or the error that stood in for one, describes the end."""

    subtype: str | None
    reason: str | None
    is_error: bool
    status: int | None
    detail: str


@dataclass
class _Judge:
    """What the stream has shown so far that decides how it ended."""

    reset_at: datetime | None = None
    limited: bool = False
    final: Finished | None = None

    def see_limit_event(self, event: RateLimitEvent) -> None:
        info = event.rate_limit_info
        if info.status == "rejected":
            self.limited = True
            if info.resets_at:
                self.reset_at = datetime.fromtimestamp(info.resets_at, UTC)

    def finish(self, ended: _Ended, base: Finished) -> Finished:
        detail = ended.detail
        if ended.is_error and (ended.status == _RATE_LIMITED or self.limited):
            return dataclasses.replace(
                base, outcome="rate-limited", reset_at=self.reset_at, error=detail
            )
        if ended.subtype in _CAPPED_SUBTYPES or ended.reason in _CAPPED_REASONS:
            return dataclasses.replace(
                base, outcome="capped", error=detail or ended.subtype
            )
        if ended.is_error:
            return dataclasses.replace(
                base, outcome="failed", error=detail or ended.subtype
            )
        return dataclasses.replace(base, outcome="succeeded")


def _detail(errors: list[str] | None, text: str | None) -> str:
    return _text("; ".join(errors or []) or text or "")


class ClaudeSdkRuntime:
    """Drives the pinned Claude Agent SDK."""

    def __init__(
        self,
        client_factory: Callable[[ClaudeAgentOptions], ClaudeSDKClient] = (
            ClaudeSDKClient
        ),
    ) -> None:
        """Wire the adapter.

        Args:
            client_factory: Makes the SDK client. Tests pass a fake.
        """
        self._factory = client_factory
        self._client: ClaudeSDKClient | None = None

    async def interrupt(self) -> None:
        """Interrupt the running turn, if there is one."""
        if self._client is not None:
            await self._client.interrupt()

    def _options(self, spec: RunSpec) -> ClaudeAgentOptions:
        derived = derive_options(spec)
        return ClaudeAgentOptions(
            cwd=derived.cwd,
            model=derived.model,
            system_prompt=derived.system_prompt,
            settings=derived.settings,
            setting_sources=cast("list[Any]", derived.setting_sources),
            permission_mode="dontAsk",
            tools=derived.tools,
            disallowed_tools=derived.disallowed_tools,
            resume=derived.resume,
            max_turns=derived.max_turns,
            max_budget_usd=derived.max_budget_usd,
            stderr=lambda line: print(line, file=sys.stderr, flush=True),
        )

    async def run(self, spec: RunSpec, prompt: str) -> AsyncIterator[RuntimeEvent]:
        """Run the session through the SDK.

        Args:
            spec: The Run's spec.
            prompt: What the Agent is woken with.

        Yields:
            The session's events, ending with one `Finished`.
        """
        judge = _Judge()
        try:
            async with self._factory(self._options(spec)) as client:
                self._client = client
                await client.query(prompt)
                try:
                    async for message in client.receive_response():
                        for event in self._events_of(message, judge):
                            yield event
                except ResultError as error:
                    if judge.final is None:
                        judge.final = self._from_error(error, judge)
        except CLINotFoundError as error:
            raise RuntimeUnavailableError(_text(error)) from error
        yield judge.final or Finished(
            outcome="failed", error="the session ended without a result"
        )

    @staticmethod
    def _from_error(error: ResultError, judge: _Judge) -> Finished:
        base = Finished(outcome="failed", session_id=error.session_id)
        ended = _Ended(
            subtype=error.subtype,
            reason=error.terminal_reason,
            is_error=True,
            status=error.api_error_status,
            detail=_detail(error.errors, error.result),
        )
        return judge.finish(ended, base)

    @staticmethod
    def _events_of(message: object, judge: _Judge) -> list[RuntimeEvent]:
        events: list[RuntimeEvent] = []
        match message:
            case SystemMessage(subtype="init"):
                events.append(Started(session_id=message.data.get("session_id")))
            case SystemMessage():
                events.append(Transcript("system", _system(message)))
                if message.subtype == "compact_boundary":
                    events.append(Compacted())
            case AssistantMessage():
                if message.error == "rate_limit":
                    judge.limited = True
                events.append(
                    Transcript("assistant", _plain(dataclasses.asdict(message)))
                )
            case UserMessage():
                events.append(Transcript("user", _plain(dataclasses.asdict(message))))
            case RateLimitEvent():
                judge.see_limit_event(message)
                info = _plain(dataclasses.asdict(message.rate_limit_info))
                events.append(Transcript("system", {"subtype": "rate_limit", **info}))
            case ResultMessage():
                judge.final = _from_result(message, judge)
        return events


def _system(message: SystemMessage) -> dict[str, Any]:
    return {"subtype": message.subtype, "data": _plain(message.data)}


def _from_result(message: ResultMessage, judge: _Judge) -> Finished:
    base = Finished(
        outcome="succeeded",
        turns=message.num_turns,
        usage=_usage_of(message.usage),
        cost_usd=message.total_cost_usd or 0.0,
        session_id=message.session_id,
    )
    ended = _Ended(
        subtype=message.subtype,
        reason=message.terminal_reason,
        is_error=message.is_error,
        status=message.api_error_status,
        detail=_detail(message.errors, message.result),
    )
    return judge.finish(ended, base)
