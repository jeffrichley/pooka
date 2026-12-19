"""The Team shape: what a YAML document must say to be a Team, and how it reads back."""

import pytest

from pooka.shape import ShapeError, dump_shape, load_shape

VALID = """\
name: hello
agents:
  - name: lead
    lead: true
    instructions: Shape the team.
    model: claude-sonnet-4-5
  - name: scribe
    instructions: |
      Append a line to notes.md.
      Keep it short.
    model: claude-haiku-4-5
    network_allowlist: [example.org]
    caps:
      turns: 12
      budget_usd: 0.5
      wall_clock_seconds: 600
    schedules:
      - cron: "*/5 * * * *"
        skip_if_late: true
        grace_seconds: 120
      - at: "2026-12-25T07:00:00"
"""


def with_agents(agents: str) -> str:
    return f"name: t\nagents:\n{agents}"


LEAD = "  - name: a\n    lead: true\n    instructions: x\n    model: m\n"
OTHER = "  - name: b\n    instructions: x\n    model: m\n"


def test_a_valid_shape_loads_with_every_field_later_tickets_read() -> None:
    shape = load_shape(VALID)

    lead, scribe = shape.agents
    assert (shape.name, lead.lead, scribe.lead) == ("hello", True, False)
    assert scribe.network_allowlist == ["example.org"]
    assert (scribe.caps.turns, scribe.caps.budget_usd) == (12, 0.5)
    assert scribe.caps.wall_clock_seconds == 600
    cron, once = scribe.schedules
    assert (cron.cron, cron.skip_if_late, cron.grace_seconds) == (
        "*/5 * * * *",
        True,
        120,
    )
    assert once.at is not None
    assert once.cron is None


def test_defaults_follow_the_spec() -> None:
    shape = load_shape(with_agents(LEAD + OTHER))

    lead, other = shape.agents
    assert lead.continuity == "resume"
    assert other.continuity == "fresh"
    assert (lead.shell, other.shell) == (False, False)
    assert other.network_allowlist == []
    assert other.compaction_window == 250_000
    assert other.caps.wall_clock_seconds == 1200
    assert other.caps.budget_usd is None


def test_dumping_then_loading_gives_the_same_shape() -> None:
    shape = load_shape(VALID)

    assert load_shape(dump_shape(shape)) == shape


@pytest.mark.parametrize(
    "document",
    [
        with_agents(OTHER),
        with_agents(LEAD + LEAD.replace("name: a", "name: c")),
        with_agents(LEAD + OTHER.replace("name: b", "name: a")),
        with_agents(LEAD + "    colour: red\n"),
        with_agents(LEAD + "    schedules: [{cron: 'not a cron'}]\n"),
        with_agents(LEAD + "    schedules: [{cron: '* * * * * *'}]\n"),
        with_agents(LEAD + "    schedules: [{}]\n"),
        with_agents(
            LEAD + "    schedules: [{cron: '* * * * *', at: '2026-12-25T07:00'}]\n"
        ),
        with_agents(LEAD + "    continuity: forever\n"),
        with_agents(LEAD + "    network_allowlist: ['https://x.org/a']\n"),
        with_agents(LEAD + "    caps: {turns: 0}\n"),
        "name: Bad Name\nagents:\n" + LEAD,
        "name: t\nagents: []\n",
        "- just\n- a list\n",
        "name: [unclosed\n",
    ],
    ids=[
        "no-lead",
        "two-leads",
        "duplicate-agent-name",
        "unknown-field",
        "bad-cron",
        "six-field-cron",
        "empty-schedule",
        "cron-and-at",
        "unknown-continuity",
        "allowlist-with-path",
        "zero-turns",
        "bad-team-name",
        "no-agents",
        "not-a-mapping",
        "not-yaml",
    ],
)
def test_an_invalid_shape_is_refused(document: str) -> None:
    with pytest.raises(ShapeError):
        load_shape(document)


def test_a_refusal_says_where_the_problem_is() -> None:
    with pytest.raises(ShapeError, match=r"agents\.0\.schedules\.0"):
        load_shape(with_agents(LEAD + "    schedules: [{cron: 'nope'}]\n"))


def test_ids_may_be_written_and_must_not_repeat() -> None:
    twice = with_agents(
        "  - {id: x, name: a, lead: true, instructions: i, model: m}\n"
        "  - {id: x, name: b, instructions: i, model: m}\n"
    )

    with pytest.raises(ShapeError, match="id"):
        load_shape(twice)
