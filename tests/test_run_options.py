"""The options the worker derives from a RunSpec: confinement, tools, caps, resume."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from helpers_worker import make_spec
from pooka.run_contract import worker_environment
from pooka.run_options import MIN_COMPACTION_WINDOW, derive_options
from pooka.shape import Caps


def settings_of(options) -> dict:
    return json.loads(options.settings)


@pytest.fixture
def spec(tmp_path: Path):
    return make_spec(tmp_path)


def test_no_settings_are_read_from_disk(spec):
    options = derive_options(spec)
    assert options.setting_sources == []
    assert options.permission_mode == "dontAsk"


def test_the_team_directory_is_the_working_directory(spec):
    assert derive_options(spec).cwd == spec.cwd


def test_file_tools_are_denied_the_home_but_the_team_directory(spec, tmp_path):
    home = tmp_path / "pooka"
    (home / "teams" / "other").mkdir(parents=True)
    deny = settings_of(derive_options(spec))["permissions"]["deny"]
    for tool in ("Read", "Edit"):
        for hidden in ("state", "runtime", "runs", "logs", "backups", "teams/other"):
            assert f"{tool}(/{home}/{hidden}/**)" in deny
    assert not any(f"{home}/teams/hello/" in rule for rule in deny)


def test_deny_rules_name_absolute_paths_with_a_double_slash(spec):
    deny = settings_of(derive_options(spec))["permissions"]["deny"]
    assert deny
    assert all(rule.startswith(("Read(//", "Edit(//")) for rule in deny)
    assert not any("///" in rule for rule in deny)


def test_credential_folders_are_denied(spec, tmp_path):
    deny = settings_of(derive_options(spec))["permissions"]["deny"]
    owner = tmp_path / "owner"
    for folder in (".aws", ".ssh", ".config/gcloud", ".azure", ".gnupg", ".claude"):
        assert f"Read(/{owner}/{folder}/**)" in deny


def test_only_the_team_directory_is_allowed_to_file_tools(spec):
    permissions = settings_of(derive_options(spec))["permissions"]
    assert f"Read(/{spec.cwd}/**)" in permissions["allow"]
    assert f"Edit(/{spec.cwd}/**)" in permissions["allow"]
    assert permissions["blockReadsOutsideWorkingDirectories"] is True
    assert permissions["defaultMode"] == "dontAsk"


def test_the_shell_sandbox_fails_closed(spec):
    sandbox = settings_of(derive_options(spec))["sandbox"]
    assert sandbox["enabled"] is True
    assert sandbox["failIfUnavailable"] is True
    assert sandbox["allowUnsandboxedCommands"] is False
    assert sandbox["excludedCommands"] == []


def test_the_temp_dir_is_writable_while_the_runtime_folder_is_not(spec):
    temp = Path(worker_environment(spec)["TMPDIR"])
    files = settings_of(derive_options(spec))["sandbox"]["filesystem"]

    assert Path(spec.cwd) in temp.parents
    assert not any(
        Path(denied) == temp or Path(denied) in temp.parents
        for denied in files["denyWrite"]
    )
    assert any(
        Path(denied) in Path(spec.runtime_dir).parents for denied in files["denyWrite"]
    )


def test_the_sandbox_hides_the_home_but_the_team_directory(spec, tmp_path):
    home = str(tmp_path / "pooka")
    files = settings_of(derive_options(spec))["sandbox"]["filesystem"]
    assert files["denyRead"] == [home]
    assert files["allowRead"] == [spec.cwd]
    assert f"{home}/state" in files["denyWrite"]
    assert f"{home}/runtime" in files["denyWrite"]
    assert spec.cwd not in files["denyWrite"]


def test_the_network_allowlist_is_the_agents(tmp_path):
    spec = make_spec(tmp_path, network_allowlist=["example.com"])
    network = settings_of(derive_options(spec))["sandbox"]["network"]
    assert network["allowedDomains"] == ["example.com"]


def test_an_agent_with_a_shell_grant_gets_the_shell(tmp_path):
    spec = make_spec(tmp_path, allowed_tools=["Read", "Write", "Bash"])
    options = derive_options(spec)
    assert "Bash" in options.tools
    assert "Bash" in settings_of(options)["permissions"]["allow"]
    assert "Bash" not in options.disallowed_tools


def test_an_agent_without_a_shell_grant_gets_no_shell(spec):
    options = derive_options(spec)
    assert "Bash" not in options.tools
    assert "Bash" in options.disallowed_tools
    assert "Bash" not in settings_of(options)["permissions"]["allow"]


def test_the_compaction_window_is_an_inline_setting(tmp_path):
    spec = make_spec(tmp_path, compaction_window=250_000)
    assert settings_of(derive_options(spec))["autoCompactWindow"] == 250_000


def test_a_window_under_the_runtime_minimum_is_raised_to_it(tmp_path):
    spec = make_spec(tmp_path, compaction_window=5_000)
    window = settings_of(derive_options(spec))["autoCompactWindow"]
    assert window == MIN_COMPACTION_WINDOW


def test_a_resume_agent_resumes_its_session(tmp_path):
    spec = make_spec(tmp_path, continuity="resume", session_id="sess-9")
    assert derive_options(spec).resume == "sess-9"


def test_a_fresh_agent_never_resumes(tmp_path):
    spec = make_spec(tmp_path, continuity="fresh", session_id="sess-9")
    assert derive_options(spec).resume is None


def test_a_resume_agent_with_no_session_yet_starts_one(tmp_path):
    spec = make_spec(tmp_path, continuity="resume", session_id=None)
    assert derive_options(spec).resume is None


def test_turns_cap_applies(tmp_path):
    spec = make_spec(tmp_path, caps=Caps(turns=7))
    assert derive_options(spec).max_turns == 7


def test_the_budget_applies_on_an_api_key(tmp_path):
    spec = make_spec(tmp_path, caps=Caps(budget_usd=1.5), auth_mode="api_key")
    assert derive_options(spec).max_budget_usd == 1.5


def test_the_budget_is_off_on_a_plan_login(tmp_path):
    spec = make_spec(tmp_path, caps=Caps(budget_usd=1.5), auth_mode="plan")
    assert derive_options(spec).max_budget_usd is None


def test_the_instructions_are_the_system_prompt(spec):
    options = derive_options(spec)
    assert options.system_prompt == spec.instructions
    assert options.model == spec.model


def test_a_run_is_told_when_it_started_in_the_workspace_timezone(tmp_path):
    spec = make_spec(
        tmp_path,
        started_at=datetime(2026, 12, 19, 16, 55, tzinfo=UTC),
        timezone="America/New_York",
    )

    prompt = derive_options(spec).system_prompt

    assert (
        prompt == f"It is now 2026-12-19 11:55 America/New_York.\n\n{spec.instructions}"
    )
