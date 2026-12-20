"""`transcript_events` and `render_transcript`: one set of briefing rules, two views."""

import json

from pooka.transcript_view import render_transcript, transcript_events


def line(role: str, *content: object) -> str:
    return json.dumps({"type": "message", "role": role, "data": {"content": content}})


def test_a_result_with_no_call_before_it_stands_alone() -> None:
    lines = [
        line("user", {"tool_use_id": "gone", "content": "late", "is_error": False})
    ]

    (event,) = transcript_events(lines)

    assert (event.kind, event.tool, event.result) == ("tool_result", None, "late")


def test_a_result_pairs_with_its_own_call_when_calls_interleave() -> None:
    lines = [
        line(
            "assistant",
            {"id": "a", "name": "Read", "input": {}},
            {"id": "b", "name": "Grep", "input": {}},
        ),
        line("user", {"tool_use_id": "b", "content": [{"text": "from grep"}]}),
        line("user", {"tool_use_id": "a", "content": "from read"}),
    ]

    events = transcript_events(lines)

    assert [(event.tool, event.result) for event in events] == [
        ("Read", "from read"),
        ("Grep", "from grep"),
    ]


def test_a_call_with_no_result_yet_has_none() -> None:
    (event,) = transcript_events(
        [line("assistant", {"id": "a", "name": "Bash", "input": {}})]
    )

    assert (event.tool, event.result) == ("Bash", None)


def test_lines_that_are_not_events_are_skipped_by_both_views() -> None:
    lines = ["not json", "[1]", json.dumps({"type": "started"}), line("user", "hi")]

    assert [event.text for event in transcript_events(lines)] == ["hi"]
    assert render_transcript(lines) == ["user: hi"]


def test_the_cli_lines_keep_their_wording_for_every_part() -> None:
    lines = [
        line("assistant", {"id": "a", "name": "Bash", "input": {"cmd": "ls"}}),
        line("user", {"tool_use_id": "a", "content": "boom", "is_error": True}),
        line("user", {"tool_use_id": "b", "content": "fine"}),
        json.dumps({"type": "result", "outcome": "failed"}),
    ]

    assert render_transcript(lines) == [
        'assistant: tool call Bash {"cmd": "ls"}',
        "user: tool error: boom",
        "user: tool result: fine",
        "result: failed",
    ]
