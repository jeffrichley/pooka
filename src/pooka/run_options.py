"""What a RunSpec means for the model runtime: confinement, tools, caps, resume.

Pure functions over a `RunSpec`, so the confinement can be checked without a model.
The settings go to the runtime inline (`setting_sources=[]`: nothing is read from
disk), in the shape the S0 spike found holds (ADR 0009, `docs/research/seatbelt.md`).
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo
from typing import Any

from pooka.home import Home
from pooka.run_contract import RunSpec

SHELL_TOOL = "Bash"
MIN_COMPACTION_WINDOW = 100_000
"""The smallest `autoCompactWindow` the runtime accepts."""

CREDENTIAL_FOLDERS = (
    ".aws",
    ".ssh",
    ".config/gcloud",
    ".azure",
    ".gnupg",
    ".claude",
)
"""Under the owner's home: where the usual credentials live."""


@dataclass(frozen=True)
class RunOptions:
    """The runtime options for one Run. Field names match `ClaudeAgentOptions`."""

    cwd: str
    model: str
    system_prompt: str
    settings: str
    tools: list[str]
    disallowed_tools: list[str]
    setting_sources: list[str] = field(default_factory=list)
    permission_mode: str = "dontAsk"
    resume: str | None = None
    max_turns: int | None = None
    max_budget_usd: float | None = None


def _rule(tool: str, path: str) -> str:
    """A path rule. `//` before the path means an absolute path, not project-relative."""
    return f"{tool}(/{path}/**)"


def _hidden_inside_home(home: Home, team_dir: Path) -> list[str]:
    """Every folder of the home a Run must not touch, but its own Team's directory."""
    hidden = [str(folder) for folder in home.directories if folder != home.teams]
    if home.teams.is_dir():
        hidden.extend(
            str(team)
            for team in sorted(home.teams.iterdir())
            if team != team_dir and team.is_dir()
        )
    return hidden


def _settings(spec: RunSpec) -> dict[str, Any]:
    home = Home(Path(spec.home_root))
    hidden = _hidden_inside_home(home, Path(spec.cwd))
    owner = Path(spec.owner_home)
    denied = [*hidden, *(str(owner / folder) for folder in CREDENTIAL_FOLDERS)]
    shell = SHELL_TOOL in spec.allowed_tools
    return {
        "permissions": {
            "defaultMode": "dontAsk",
            "deny": [_rule(tool, path) for path in denied for tool in ("Read", "Edit")],
            "allow": [
                _rule("Read", spec.cwd),
                _rule("Edit", spec.cwd),
                *([SHELL_TOOL] if shell else []),
            ],
            "blockReadsOutsideWorkingDirectories": True,
        },
        "sandbox": {
            "enabled": True,
            "failIfUnavailable": True,
            "allowUnsandboxedCommands": False,
            "excludedCommands": [],
            "autoAllowBashIfSandboxed": True,
            "filesystem": {
                # Reads: the whole home, with the Team's own directory let back in.
                # Writes: only what is inside the home but not the Team's directory
                # (the sandbox already writes nowhere but the working directory).
                "denyRead": [spec.home_root],
                "allowRead": [spec.cwd],
                "denyWrite": hidden,
            },
            "network": {"allowedDomains": list(spec.network_allowlist)},
        },
        "autoCompactWindow": max(spec.compaction_window, MIN_COMPACTION_WINDOW),
    }


def _system_prompt(spec: RunSpec) -> str:
    """The Agent's instructions, led by the time the Run started if the spec has it."""
    if spec.started_at is None:
        return spec.instructions
    local = spec.started_at.astimezone(ZoneInfo(spec.timezone))
    return f"It is now {local:%Y-%m-%d %H:%M} {spec.timezone}.\n\n{spec.instructions}"


def derive_options(spec: RunSpec) -> RunOptions:
    """Work out the runtime options for one Run.

    Args:
        spec: The Run's spec.

    Returns:
        The options. An Agent without the shell tool in `allowed_tools` has no shell:
        it is left out of `tools`, never allowed, and listed as disallowed.
    """
    shell = SHELL_TOOL in spec.allowed_tools
    return RunOptions(
        cwd=spec.cwd,
        model=spec.model,
        system_prompt=_system_prompt(spec),
        settings=json.dumps(_settings(spec)),
        tools=list(spec.allowed_tools),
        disallowed_tools=[] if shell else [SHELL_TOOL],
        resume=spec.session_id if spec.continuity == "resume" else None,
        max_turns=spec.caps.turns,
        max_budget_usd=spec.caps.budget_usd if spec.auth_mode == "api_key" else None,
    )
