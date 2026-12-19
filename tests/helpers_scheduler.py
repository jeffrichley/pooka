"""Doubles and builders for the scheduler's tests."""

import asyncio
from collections import defaultdict
from datetime import UTC, datetime

from pooka.core.run import Run
from pooka.run_contract import Outcome
from pooka.supervisor import RunsRefusedError


def team_yaml(**schedules: str) -> str:
    """A Team `hello` with a Lead and the Agents named, each with its Schedule lines.

    Each keyword is an Agent; its value is the YAML of one Schedule's body, or `""` for
    an Agent with none, such as `scribe='cron: "*/5 * * * *"'`.
    """
    lines = [
        "name: hello",
        "agents:",
        "  - name: lead",
        "    lead: true",
        "    instructions: Lead.",
        "    model: claude-sonnet-4-5",
    ]
    for agent, schedule in schedules.items():
        lines += [
            f"  - name: {agent}",
            f"    instructions: Work as {agent}.",
            "    model: claude-haiku-4-5",
        ]
        if schedule:
            lines += ["    schedules:"]
            parts = schedule.split(";")
            lines += [f"      - {parts[0].strip()}"]
            lines += [f"        {part.strip()}" for part in parts[1:]]
    return "\n".join(lines) + "\n"


def fake_run(
    team: str,
    agent: str,
    wake_id: str | None,
    outcome: Outcome = "succeeded",
    reset_at: datetime | None = None,
) -> Run:
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    return Run(
        id=f"run-{wake_id}",
        workspace_id="w",
        team=team,
        agent=agent,
        wake_id=wake_id,
        started_at=moment,
        ended_at=moment,
        outcome=outcome,
        model="m",
        turns=0,
        input_tokens=0,
        output_tokens=0,
        cache_read_tokens=0,
        cache_creation_tokens=0,
        cost_usd=0.0,
        session_id=None,
        compactions=0,
        transcript=None,
        rate_limit_reset_at=reset_at,
        error=None,
    )


class FakeStarter:
    """A Run supervisor double: records starts, and holds each Run until released."""

    def __init__(self, *, hold: bool = False) -> None:
        self.hold = hold
        self.refuse = False
        self.fail_with: Exception | None = None
        self.ends: list[tuple[Outcome, datetime | None]] = []
        """How the next Runs end, one entry each, in order; then they succeed."""
        self.started: list[tuple[str, str, str | None]] = []
        self.in_flight = 0
        self.peak = 0
        self.double_runs: list[str] = []
        self._running: set[str] = set()
        self.live: set[str] = set()
        """The wakes whose Run is going right now."""
        self._gates: defaultdict[str, asyncio.Event] = defaultdict(asyncio.Event)

    async def start(self, team: str, agent: str, *, wake_id: str | None = None) -> Run:
        if self.refuse:
            raise RunsRefusedError("refused")
        if self.fail_with is not None:
            raise self.fail_with
        self.started.append((team, agent, wake_id))
        if agent in self._running:
            self.double_runs.append(agent)
        self._running.add(agent)
        self.in_flight += 1
        if wake_id is not None:
            self.live.add(wake_id)
        self.peak = max(self.peak, self.in_flight)
        try:
            if self.hold and wake_id is not None:
                await self._gates[wake_id].wait()
        finally:
            self.in_flight -= 1
            self.live.discard(wake_id or "")
            self._running.discard(agent)
        outcome, reset_at = self.ends.pop(0) if self.ends else ("succeeded", None)
        return fake_run(team, agent, wake_id, outcome, reset_at)

    @property
    def holding(self) -> set[str]:
        """The wakes whose Run is parked at its gate, not yet released."""
        return {w for w in self.live if not self._gates[w].is_set()}

    def release(self, wake_id: str) -> None:
        self._gates[wake_id].set()

    def release_all(self) -> None:
        self.hold = False
        for gate in self._gates.values():
            gate.set()

    @property
    def agents_started(self) -> list[str]:
        return [agent for _, agent, _ in self.started]
