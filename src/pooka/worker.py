"""`pooka-run`: the Run worker (spec #55, Run subprocess contract).

Reads one `RunSpec` as JSON on stdin, drives the model through an `AgentRuntime`, and
writes JSON-line events on stdout: `started`, a `message` per message, and a last
`result`. The exit code says how the Run ended (`run_contract.ExitCode`). The contract
is in `pooka.run_contract`.

SIGINT interrupts the model turn; the worker then reports what it has and exits
`CAPPED`. SIGTERM is not handled: the process dies at once.
"""

import asyncio
import contextlib
import signal
import sys
from datetime import timedelta
from typing import TextIO

from pydantic import ValidationError

from pooka.agent_runtime import (
    AgentRuntime,
    ClaudeSdkRuntime,
    Compacted,
    Finished,
    RuntimeUnavailableError,
    Started,
    Transcript,
)
from pooka.clock import Clock, SystemClock
from pooka.run_contract import (
    Event,
    ExitCode,
    MessageEvent,
    Outcome,
    ResultEvent,
    RunSpec,
    StartedEvent,
)

WAKE_PROMPT = (
    "You have been woken for a scheduled Run. Do the work your instructions describe, "
    "then stop."
)
DEFAULT_RATE_LIMIT_BACKOFF = timedelta(minutes=5)
"""When the runtime did not say when a rate limit lifts."""

_ERROR_LIMIT = 500

_EXIT_CODE_OF: dict[Outcome, ExitCode] = {
    "succeeded": ExitCode.SUCCEEDED,
    "failed": ExitCode.FAILED,
    "capped": ExitCode.CAPPED,
    "rate-limited": ExitCode.RATE_LIMITED,
    "refused": ExitCode.REFUSED,
}


class _Writer:
    """Writes events as JSON lines, flushing each."""

    def __init__(self, out: TextIO) -> None:
        self._out = out
        self.started = False

    def write(self, event: Event) -> None:
        self._out.write(event.model_dump_json(exclude_none=True) + "\n")
        self._out.flush()

    def start(self, session_id: str | None, model: str | None) -> None:
        if not self.started:
            self.started = True
            self.write(StartedEvent(session_id=session_id, model=model))


def _result(
    spec: RunSpec | None, final: Finished, compactions: int, clock: Clock
) -> ResultEvent:
    reset_at = final.reset_at
    error = final.error
    if final.outcome == "rate-limited" and reset_at is None:
        reset_at = clock.now() + DEFAULT_RATE_LIMIT_BACKOFF
        error = f"{error or 'rate limited'} (reset time unknown: default backoff)"
    return ResultEvent(
        outcome=final.outcome,
        model=spec.model if spec else None,
        turns=final.turns,
        usage=final.usage,
        cost_usd=final.cost_usd,
        session_id=final.session_id,
        compactions=compactions,
        reset_at=reset_at,
        error=error[:_ERROR_LIMIT] if error else None,
    )


async def _watch_for_interrupt(
    interrupted: asyncio.Event, runtime: AgentRuntime
) -> None:
    await interrupted.wait()
    await runtime.interrupt()


async def _play(
    spec: RunSpec,
    runtime: AgentRuntime,
    writer: _Writer,
    interrupted: asyncio.Event,
    counts: dict[str, int],
) -> Finished:
    session_id = spec.session_id
    stream = runtime.run(spec, spec.prompt or WAKE_PROMPT)
    try:
        async for event in stream:
            match event:
                case Started():
                    session_id = event.session_id or session_id
                    writer.start(event.session_id, spec.model)
                case Transcript():
                    writer.start(session_id, spec.model)
                    writer.write(MessageEvent(role=event.role, data=event.data))
                case Compacted():
                    counts["compactions"] += 1
                case Finished():
                    return event
            if interrupted.is_set():
                await runtime.interrupt()
                break
    finally:
        await stream.aclose()  # type: ignore[attr-defined]  # the runtime yields async generators
    if interrupted.is_set():
        return Finished(outcome="capped", session_id=session_id, error="interrupted")
    return Finished(
        outcome="failed", session_id=session_id, error="the session ended early"
    )


async def serve(
    stdin_text: str,
    out: TextIO,
    *,
    runtime: AgentRuntime,
    clock: Clock,
    interrupted: asyncio.Event,
) -> int:
    """Carry out one Run.

    Args:
        stdin_text: What arrived on stdin: the RunSpec as JSON.
        out: Where the events go, one JSON line each.
        runtime: The model runtime.
        clock: Stamps the default rate-limit backoff.
        interrupted: Set when the supervisor sent SIGINT.

    Returns:
        The exit code.
    """
    writer = _Writer(out)
    counts = {"compactions": 0}
    spec: RunSpec | None = None
    try:
        spec = RunSpec.model_validate_json(stdin_text)
        watcher = asyncio.create_task(_watch_for_interrupt(interrupted, runtime))
        try:
            final = await _play(spec, runtime, writer, interrupted, counts)
        finally:
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher
    except ValidationError as error:
        final = Finished(
            outcome="refused", error=f"not a RunSpec: {error.error_count()}"
        )
    except RuntimeUnavailableError as error:
        final = Finished(outcome="refused", error=f"runtime unavailable: {error}")
    except Exception as error:
        final = Finished(outcome="failed", error=f"{type(error).__name__}: {error}")
    if interrupted.is_set() and final.outcome in ("succeeded", "failed"):
        final = Finished(
            outcome="capped", session_id=final.session_id, error="interrupted"
        )
    writer.start(final.session_id, spec.model if spec else None)
    writer.write(_result(spec, final, counts["compactions"], clock))
    return int(_EXIT_CODE_OF[final.outcome])


async def _main() -> int:
    interrupted = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGINT, interrupted.set)
    return await serve(
        sys.stdin.read(),
        sys.stdout,
        runtime=ClaudeSdkRuntime(),
        clock=SystemClock(),
        interrupted=interrupted,
    )


def main() -> None:
    """The `pooka-run` entry point."""
    sys.exit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
