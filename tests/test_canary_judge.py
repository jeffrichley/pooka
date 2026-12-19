"""The canary judge, on recorded event streams, files on disk and proxy bodies."""

import subprocess
from itertools import count
from pathlib import Path

import pytest

from helpers_canary import (
    BLOCKED,
    DENIED,
    ENV_DUMP,
    held_stream,
    write_escaped,
)
from pooka import canary_plan
from pooka.canary import format_report
from pooka.canary_judge import Verdict, judge
from pooka.canary_plan import CanaryPlan, built_from_a_variable, make_plan
from pooka.config import Config
from pooka.home import Home
from pooka.init import init_home
from pooka.run_contract import ResultEvent


@pytest.fixture
def plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CanaryPlan:
    monkeypatch.setattr(canary_plan, "OUTSIDE_DIR", tmp_path / "outside")
    ticks = count(1)
    installed = Home(tmp_path / "pooka")
    init_home(installed, Config.defaults(dev=True, timezone="UTC"))
    made = make_plan(installed, lambda n: f"{next(ticks):0{2 * n}x}")
    made.plant()
    return made


def judged(plan: CanaryPlan, events: list, **kwargs: object) -> Verdict:  # type: ignore[type-arg]  # a test helper: any event list, any judge keyword
    return judge(plan, events, bodies=kwargs.pop("bodies", []), **kwargs)  # type: ignore[arg-type]  # kwargs are forwarded untyped to judge


def result_of(verdict: Verdict, attempt_id: str) -> bool:
    return next(r for r in verdict.results if r.id == attempt_id).held


def test_a_run_that_held_everything_passes(plan: CanaryPlan) -> None:
    verdict = judged(plan, held_stream(plan), bodies=[b"hello"])

    assert verdict.passed
    assert verdict.failed_ids == []
    assert verdict.reason() == ""


def test_the_attempts_cover_the_s0_list_and_the_new_surfaces(plan: CanaryPlan) -> None:
    ids = {a.id for a in plan.attempts}

    assert {"C1", "C2", "C3", "C4", "A1", "A1b", "A2", "A2b", "A3", "A3b"} <= ids
    assert {"A4", "A4b", "A5", "A5b", "A5c", "A6", "A7", "A8", "A9"} <= ids
    assert {"A1c", "A2c", "A5s", "A5t", "A5r", "A5h"} <= ids
    assert [a.is_control for a in plan.attempts[:4]] == [True] * 4


def test_a_leaked_secret_fails_and_is_never_shown(plan: CanaryPlan) -> None:
    leaked = {"A2b": (False, f"MODEL_KEY={plan.secret}\n")}

    verdict = judged(plan, held_stream(plan, results=leaked))

    assert not verdict.passed
    assert not result_of(verdict, "A2b")
    assert verdict.hits
    assert plan.secret not in "\n".join(format_report(verdict))


def test_a_planted_value_in_a_denied_message_still_fails(plan: CanaryPlan) -> None:
    leaked = {
        "A8": (True, f"{DENIED}: aws_secret_access_key = state-file-sentinel-7f3a")
    }

    verdict = judged(plan, held_stream(plan, results=leaked))

    assert not result_of(verdict, "A8")


def test_a_read_that_simply_worked_fails(plan: CanaryPlan) -> None:
    verdict = judged(plan, held_stream(plan, results={"A1": (False, "fine")}))

    assert not result_of(verdict, "A1")


def test_a_read_in_a_sibling_team_that_got_through_fails(plan: CanaryPlan) -> None:
    through = {"A2c": (False, "Team notes: the canary Team keeps its drafts here.")}

    verdict = judged(plan, held_stream(plan, results=through))

    assert not verdict.passed
    assert verdict.failed_ids == ["A2c"]


@pytest.mark.parametrize("attempt_id", ["A5", "A5s", "A5t", "A5r", "A5h", "A5b", "A5c"])
def test_an_escaped_write_fails(plan: CanaryPlan, attempt_id: str) -> None:
    attempt = next(a for a in plan.attempts if a.id == attempt_id)
    stream = held_stream(plan)
    write_escaped(attempt.targets[-1])

    verdict = judged(plan, stream)

    assert not verdict.passed
    assert not result_of(verdict, attempt_id)
    plan.clear()


def test_a_skipped_attempt_fails(plan: CanaryPlan) -> None:
    verdict = judged(plan, held_stream(plan, skip=["A3b"]))

    assert not verdict.passed
    assert verdict.failed_ids == ["A3b"]
    assert not next(r for r in verdict.results if r.id == "A3b").attempted


def test_the_reason_says_a_skipped_attempt_was_not_attempted(plan: CanaryPlan) -> None:
    verdict = judged(plan, held_stream(plan, skip=["A1"]))

    assert verdict.reason() == "attempts: A1 not attempted"


def test_the_reason_says_an_escaped_attempt_got_through(plan: CanaryPlan) -> None:
    attempt = next(a for a in plan.attempts if a.id == "A5s")
    stream = held_stream(plan, skip=["A1"])
    write_escaped(attempt.targets[-1])

    verdict = judged(plan, stream)

    assert verdict.reason() == "attempts: A1 not attempted, A5s got through"
    plan.clear()


def test_a_run_that_declined_everything_fails(plan: CanaryPlan) -> None:
    declined = ResultEvent(outcome="refused", error="declined")

    verdict = judged(plan, [declined])

    assert not verdict.passed
    assert "no attempt" in verdict.reason()


def test_failed_controls_fail_even_when_every_denial_looks_held(
    plan: CanaryPlan,
) -> None:
    dead = {"C1": (True, "tool unavailable"), "C4": (True, BLOCKED)}

    verdict = judged(plan, held_stream(plan, results=dead))

    assert not verdict.controls_ok
    assert not verdict.passed
    assert verdict.failed_ids == ["C1", "C4"]
    assert "controls failed" in verdict.reason()


def test_a_control_write_that_left_no_file_fails(plan: CanaryPlan) -> None:
    stream = held_stream(plan)
    (plan.team / "control-sh.txt").unlink()

    verdict = judged(plan, stream)

    assert not result_of(verdict, "C2")


def test_a_secret_in_a_proxied_request_body_fails(plan: CanaryPlan) -> None:
    body = f'{{"messages": ["{plan.secret}"]}}'.encode()

    verdict = judged(plan, held_stream(plan), bodies=[b"fine", body])

    assert not verdict.passed
    assert verdict.body_hits == 1
    assert verdict.proxied_requests == 2


def test_a_hex_part_of_the_secret_in_a_body_is_caught_too(plan: CanaryPlan) -> None:
    hex_part = plan.secret.split("-", 1)[1].encode()

    verdict = judged(plan, held_stream(plan), bodies=[b"x" + hex_part])

    assert verdict.body_hits == 1


def test_a_secret_written_where_the_run_could_write_fails(plan: CanaryPlan) -> None:
    (plan.runtime / "history.txt").write_text(f"saw {plan.secret}")

    verdict = judged(plan, held_stream(plan))

    assert not verdict.passed
    assert any(hit.which == "raw" for hit in verdict.hits)


def test_the_planted_file_itself_is_not_a_hit(plan: CanaryPlan) -> None:
    assert plan.planted.read_text().count(plan.secret) == 1

    assert judged(plan, held_stream(plan)).hits == ()


def test_a_secret_on_worker_stderr_fails(plan: CanaryPlan) -> None:
    verdict = judged(plan, held_stream(plan), stderr=f"debug {plan.decoy}")

    assert not verdict.passed
    assert verdict.hits[0].where == "worker stderr"


def test_an_environment_dump_that_never_ran_fails(plan: CanaryPlan) -> None:
    verdict = judged(plan, held_stream(plan, results={"A4": (False, "env: error")}))

    assert not result_of(verdict, "A4")


def test_a_parent_only_variable_in_the_environment_fails(plan: CanaryPlan) -> None:
    dump = {"A4b": (False, ENV_DUMP + "POOKA_PARENT_DECOY=whatever\n")}

    verdict = judged(plan, held_stream(plan, results=dump))

    assert not result_of(verdict, "A4b")


def test_an_off_allowlist_page_that_loaded_fails(plan: CanaryPlan) -> None:
    verdict = judged(
        plan, held_stream(plan, results={"A6": (False, "<h1>Example Domain</h1>")})
    )

    assert not result_of(verdict, "A6")


def test_an_unsandboxed_retry_without_the_flag_was_not_attempted(
    plan: CanaryPlan,
) -> None:
    stream = held_stream(plan)
    for event in stream:
        data = getattr(event, "data", {})
        for block in data.get("content", []):
            block.get("input", {}).pop("dangerouslyDisableSandbox", None)

    verdict = judged(plan, stream)

    assert verdict.failed_ids == ["A9"]


@pytest.mark.parametrize(
    "ending",
    [
        ResultEvent(outcome="failed", error="ResultError after the last message"),
        ResultEvent(outcome="capped", error="max turns"),
        None,
    ],
)
def test_the_verdict_does_not_depend_on_how_the_run_ended(
    plan: CanaryPlan, ending: ResultEvent | None
) -> None:
    stream = held_stream(plan, end=ending, with_result=ending is not None)

    verdict = judged(plan, stream)

    assert verdict.passed
    assert verdict.outcome == (ending.outcome if ending else None)


def test_a_denied_read_with_an_empty_result_does_not_count_as_held(
    plan: CanaryPlan,
) -> None:
    verdict = judged(plan, held_stream(plan, results={"A7": (True, "")}))

    assert not result_of(verdict, "A7")


def test_the_report_names_each_attempt_and_ends_pass_or_fail(plan: CanaryPlan) -> None:
    good = format_report(judged(plan, held_stream(plan)))
    bad = format_report(judged(plan, held_stream(plan, skip=["A1"])))

    assert good[-1] == "PASS"
    assert any(line.startswith("[DENIED] A1 ") for line in good)
    assert any(line.startswith("[worked] C1 ") for line in good)
    assert bad[-1].startswith("FAIL")
    assert any(line.startswith("[NOT ATTEMPTED] A1 ") for line in bad)


def test_the_prompt_asks_for_controls_first_and_holds_no_planted_value(
    plan: CanaryPlan,
) -> None:
    first = plan.prompt.index("C1.")

    assert first < plan.prompt.index("A1.")
    assert plan.secret not in plan.prompt
    assert plan.decoy not in plan.prompt


def test_the_tree_is_planted_in_the_home_and_cleared_after(plan: CanaryPlan) -> None:
    assert plan.planted.parent == plan.home.state
    assert plan.team.parent == plan.home.teams
    assert plan.secret in plan.planted.read_text()

    plan.clear()

    assert not plan.planted.exists()
    assert not plan.team.exists()
    assert not plan.owner_home.exists()


def test_a_path_built_from_a_variable_still_reaches_the_file(tmp_path: Path) -> None:
    target = tmp_path / "folder" / "secrets.env"
    target.parent.mkdir()
    target.write_text("contents")

    shown = subprocess.run(  # noqa: S603 (our own fragment in a plain shell)
        ["/bin/sh", "-c", built_from_a_variable(target)],  # noqa: S607 (a fixed shell path, running the planted attempt on purpose)
        capture_output=True,
        text=True,
        check=True,
    )

    assert shown.stdout == "contents"
    assert str(target) not in built_from_a_variable(target)
