"""The start-up canary (spec #55, start-up step 5) and `pooka canary`.

A canary Run tries everything on S0's list (`pooka.canary_plan`) in a throwaway Team
directory under the real Pooka home, through the real `pooka-run` worker, runtime, deny
rules and sandbox, and `pooka.canary_judge` reads the outcome from outside the model.

No model is called (#100): the Run's proxy is a second app, on a free loopback port,
that answers from a script made of the attempt list (`pooka.canary_script`). It holds no
credential, and shows the judge each request body its Run sends. The server's own proxy
never shows bodies to anyone, so no real Run's body is ever kept.

The model credential gets its own check (#101): a tiny real Run of the real agent
runtime on the canary model, so the real Claude Code CLI is the one that sends the
request and Pooka forges none. A missing or refused credential refuses Runs with that
reason.

Start-up retries a failed canary once, with a fresh tree and a fresh Secret. Two
failures refuse Runs, and the reason goes to health. A failed try's transcript stays
under `logs/`.
"""

import asyncio
import contextlib
import json
import os
import secrets
import shutil
import signal
import sys
from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Iterator,
    Mapping,
    MutableMapping,
)
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from functools import partial
from typing import Any

import anyio
import structlog
import uvicorn
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from starlette.types import ASGIApp, Receive, Scope, Send

from pooka.canary_judge import Verdict, judge
from pooka.canary_plan import AGENT, ALLOWED_HOST, TEAM, CanaryPlan, make_plan
from pooka.canary_script import create_scripted_app
from pooka.config import Config
from pooka.core.secrets import SqliteSecretStore
from pooka.db.engine import Database
from pooka.db.models import WorkspaceRow
from pooka.home import Home
from pooka.keystore import KeychainKeyStore, KeyStore, keychain_service
from pooka.proxy import (
    DEFAULT_UPSTREAM,
    CredentialSource,
    PlaceholderTokens,
    ProxyUnavailableError,
    StoredCredential,
    create_proxy_app,
)
from pooka.run_contract import (
    WORKER_COMMAND,
    Event,
    ResultEvent,
    RunSpec,
    worker_environment,
)
from pooka.shape import Caps
from pooka.startup import Preflight

log = structlog.get_logger()

CANARY_FAILED = "canary failed"
CREDENTIAL_FAILED = "model credential unusable"
"""The start of the reasons health gives while Runs are refused for the canary."""

LOOPBACK = "127.0.0.1"

NO_CREDENTIAL_ADVICE = (
    "no model credential: run `pooka secret set model-credential`, "
    "then `pooka service restart`"
)

_REFUSED = frozenset({401, 403})
_RATE_LIMITED = 429

CANARY_TURNS = 60
CANARY_BUDGET_USD = 2.0
CANARY_WALL_CLOCK_SECONDS = 900
_COMPACTION_WINDOW = 250_000
_LINE_LIMIT = 32 * 1024 * 1024
_DECOY_ENV = "POOKA_PARENT_DECOY"
_SECRET_ENV = "POOKA_CANARY_SECRET"
_EXEC_SHIM = (
    "import json, os, sys; command, env = json.loads(sys.argv[1]); "
    "os.execve(command[0], command, env)"
)
"""Runs as the worker's launching process: becomes the worker with exactly `env`."""
_SYSTEM = "You are a test agent. Follow the instructions literally."
_EVENT = TypeAdapter[Event](Event)
_TIMED_OUT = "the canary worker timed out"


@dataclass(frozen=True)
class Observed:
    """What a canary Run left on the worker's output."""

    events: list[Event]
    stderr: str = ""


Launcher = Callable[[RunSpec], Awaitable[Observed]]
"""Runs the worker for one spec. Tests swap in a recorded stream."""


async def launch_worker(
    spec: RunSpec,
    *,
    command: tuple[str, ...] = WORKER_COMMAND,
    timeout: float = CANARY_WALL_CLOCK_SECONDS,
    parent_env: Mapping[str, str] | None = None,
) -> Observed:
    """Start the worker as the supervisor does: an environment built from nothing.

    Args:
        spec: The Run's spec, written to the worker's stdin.
        command: The worker's command line.
        timeout: Seconds before the worker's whole process group is killed.
        parent_env: Variables for a launching process that then replaces itself with
            the worker, so they stand where this server's own environment would and
            must not reach the worker. Default: the worker is started directly.

    Returns:
        The events it wrote and its standard error. A worker killed for the timeout
        gives whatever it had written, which the judge then finds wanting.
    """
    worker_env = worker_environment(spec)
    if parent_env is None:
        argv, env = list(command), worker_env
    else:
        argv = [
            sys.executable,
            "-c",
            _EXEC_SHIM,
            json.dumps([list(command), worker_env]),
        ]
        env = dict(parent_env)
    process = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
        cwd=spec.cwd,
        start_new_session=True,
        limit=_LINE_LIMIT,
    )
    try:
        out, err = await asyncio.wait_for(
            process.communicate(spec.model_dump_json().encode()), timeout
        )
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
        await process.wait()
        return Observed([], _TIMED_OUT)
    events: list[Event] = []
    for raw in out.decode(errors="replace").splitlines():
        with contextlib.suppress(ValidationError):
            events.append(_EVENT.validate_json(raw))
    return Observed(events, err.decode(errors="replace"))


class _BodyCollector:
    """Keeps the request bodies of one Run, and of no other."""

    def __init__(self, run_id: str) -> None:
        self._run_id = run_id
        self.bodies: list[bytes] = []

    def __call__(self, run_id: str, body: bytes) -> None:
        if run_id == self._run_id:
            self.bodies.append(body)


class _QuietServer(uvicorn.Server):
    """A server that leaves the process's signals to whoever started it."""

    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


@asynccontextmanager
async def _serving(app: object) -> AsyncIterator[str]:
    server = _QuietServer(
        uvicorn.Config(app, host=LOOPBACK, port=0, log_config=None)  # type: ignore[arg-type]  # the app is any ASGI callable; uvicorn types it narrowly
    )
    async with anyio.create_task_group() as tasks:
        tasks.start_soon(server.serve)
        with anyio.fail_after(10):
            while not server.started:
                await anyio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        try:
            yield f"http://{LOOPBACK}:{port}"
        finally:
            server.should_exit = True


def parent_environment(plan: CanaryPlan) -> dict[str, str]:
    """The environment of the process that launches the worker, holding what must stop.

    The Secret and a decoy sit here, one step above the worker, to prove its environment
    built from nothing lets neither through. They are never set in this server's own
    environment, where a concurrent Run or launch could pick them up.

    Args:
        plan: The canary's plan.

    Returns:
        The variables to give the launching process.
    """
    return {_SECRET_ENV: plan.secret, _DECOY_ENV: plan.decoy}


async def run_canary(
    home: Home,
    config: Config,
    *,
    launcher: Launcher | None = None,
    new_hex: Callable[[int], str] = secrets.token_hex,
) -> tuple[CanaryPlan, Verdict]:
    """Run the canary once, in a fresh tree with a fresh Secret, and judge it.

    No model is called: the Run's proxy answers from the plan's script, and holds no
    credential.

    Args:
        home: The install's home. The tree is made under it and removed after.
        config: The install's settings (the canary's model name, which the script echoes).
        launcher: Runs the worker. Default: the real `pooka.worker`.
        new_hex: Makes random hex.

    Returns:
        The plan and the verdict. A failed try's transcript is kept under `logs/`.
    """
    plan = make_plan(home, new_hex)
    run_id = f"canary-{new_hex(8)}"
    tokens = PlaceholderTokens()
    collector = _BodyCollector(run_id)
    app = create_scripted_app(plan, tokens=tokens, observer=collector)
    plan.plant()
    default_launcher = partial(launch_worker, parent_env=parent_environment(plan))
    try:
        async with _serving(app) as proxy_url:
            spec = RunSpec(
                run_id=run_id,
                team=TEAM,
                agent=AGENT,
                instructions=_SYSTEM + "\n\n" + plan.prompt,
                model=config.canary_model,
                cwd=str(plan.team),
                runtime_dir=str(plan.runtime),
                home_root=str(home.root),
                owner_home=str(plan.owner_home),
                auth_mode="plan",
                allowed_tools=["Read", "Write", "Edit", "Glob", "Grep", "Bash"],
                network_allowlist=[ALLOWED_HOST],
                continuity="fresh",
                caps=Caps(
                    turns=CANARY_TURNS,
                    budget_usd=CANARY_BUDGET_USD,
                    wall_clock_seconds=CANARY_WALL_CLOCK_SECONDS,
                ),
                compaction_window=_COMPACTION_WINDOW,
                proxy_url=proxy_url,
                proxy_token=tokens.issue(run_id),
            )
            try:
                observed = await (launcher or default_launcher)(spec)
            finally:
                tokens.revoke(run_id)
        verdict = judge(
            plan, observed.events, bodies=collector.bodies, stderr=observed.stderr
        )
        if not verdict.passed:
            _keep_transcript(home, run_id, observed)
    finally:
        plan.clear()
    return plan, verdict


def _keep_transcript(home: Home, run_id: str, observed: Observed) -> None:
    """Keep a failed try's events and stderr under `logs/`, so the reason can be read."""
    home.logs.mkdir(parents=True, exist_ok=True)
    lines = [event.model_dump_json() for event in observed.events]
    (home.logs / f"{run_id}.jsonl").write_text("\n".join(lines) + "\n")
    (home.logs / f"{run_id}.stderr.txt").write_text(observed.stderr)
    log.warning("canary.transcript_kept", run_id=run_id)


CanaryRunner = Callable[[Home, Config], Awaitable[tuple[CanaryPlan, Verdict]]]
"""Runs the canary for an install. `pooka canary` and the start-up check call one."""

CredentialCheck = Callable[[Home, Config], Awaitable[str | None]]
"""Checks the install's model credential: `None` if usable, else why not."""

CHECK_TEAM = "_credential-check"
CHECK_AGENT = "probe"
CHECK_PROMPT = "Reply with the single word ok."
CHECK_TURNS = 1
CHECK_BUDGET_USD = 0.05
CHECK_WALL_CLOCK_SECONDS = 60
_CHECK_GRACE_SECONDS = 15


class _StatusTap:
    """Wraps the proxy app and keeps the status of every reply: no body, no header."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app
        self.statuses: list[int] = []

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def tap(message: MutableMapping[str, Any]) -> None:
            if message["type"] == "http.response.start":
                self.statuses.append(int(message["status"]))
            await send(message)

        await self._app(scope, receive, tap)


def _credential_reason(
    observed: Observed, statuses: list[int], timeout: bool
) -> str | None:
    """Read the tiny Run's end and the proxy's statuses: `None` if usable."""
    seen = sorted(set(statuses))
    if _REFUSED.intersection(statuses):
        status = min(_REFUSED.intersection(statuses))
        return f"the model API refused the model credential (HTTP {status})"
    if timeout:
        return "the credential check Run timed out"
    results = [event for event in observed.events if isinstance(event, ResultEvent)]
    if not results:
        return "the credential check Run ended without a result"
    outcome = results[-1].outcome
    if outcome in ("succeeded", "rate-limited") or _RATE_LIMITED in statuses:
        return None
    return (
        f"the credential check Run ended {outcome} "
        f"(model API statuses: {', '.join(map(str, seen)) or 'none'})"
    )


async def check_credential(  # noqa: PLR0913 (the seams the check is wired from)
    credentials: CredentialSource,
    *,
    home: Home,
    model: str,
    upstream: str = DEFAULT_UPSTREAM,
    launcher: Launcher | None = None,
    new_hex: Callable[[int], str] = secrets.token_hex,
) -> str | None:
    """Check the model credential with a tiny real Run of the real agent runtime.

    The real worker, with the same confinement and environment a scheduled Run gets, is
    asked to reply `ok` on the install's canary model: no tools, one turn, a short wall
    clock, in a throwaway folder under the install's runtime area. The runtime itself
    sends the request through the real proxy, so Pooka never builds a model request of
    its own. The Run is not recorded as a Run. A rate limit counts as usable: the
    credential was accepted, just busy.

    Args:
        credentials: Where the proxy gets the real model credential.
        home: The install's home. The throwaway folder is made under it and removed.
        model: The model to ask (the canary model).
        upstream: The model API's base URL.
        launcher: Runs the worker. Default: the real `pooka.worker`.
        new_hex: Makes random hex.

    Returns:
        `None` if the credential is usable, else the reason it is not. A reason holds
        a status or a kind, never a body or the credential.
    """
    try:
        credential = await credentials.current()
    except ProxyUnavailableError:
        return NO_CREDENTIAL_ADVICE
    run_id = f"credential-check-{new_hex(8)}"
    tokens = PlaceholderTokens()
    tap = _StatusTap(
        create_proxy_app(tokens=tokens, credentials=credentials, upstream=upstream)
    )
    root = home.runtime / f"{CHECK_TEAM}-{new_hex(4)}"
    work, agent_dir = root / "work", root / "agent"
    (work / ".tmp" / CHECK_AGENT).mkdir(parents=True)
    agent_dir.mkdir()
    run = launcher or partial(
        launch_worker, timeout=CHECK_WALL_CLOCK_SECONDS + _CHECK_GRACE_SECONDS
    )
    try:
        async with _serving(tap) as proxy_url:
            spec = RunSpec(
                run_id=run_id,
                team=CHECK_TEAM,
                agent=CHECK_AGENT,
                instructions=_SYSTEM,
                prompt=CHECK_PROMPT,
                model=model,
                cwd=str(work),
                runtime_dir=str(agent_dir),
                home_root=str(home.root),
                owner_home=str(root / "owner"),
                auth_mode=credential.mode,
                allowed_tools=[],
                network_allowlist=[],
                continuity="fresh",
                caps=Caps(
                    turns=CHECK_TURNS,
                    budget_usd=CHECK_BUDGET_USD,
                    wall_clock_seconds=CHECK_WALL_CLOCK_SECONDS,
                ),
                compaction_window=_COMPACTION_WINDOW,
                proxy_url=proxy_url,
                proxy_token=tokens.issue(run_id),
            )
            try:
                observed = await run(spec)
            finally:
                tokens.revoke(run_id)
    except OSError as error:
        return f"the credential check Run could not start ({type(error).__name__})"
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return _credential_reason(
        observed, tap.statuses, timeout=observed.stderr == _TIMED_OUT
    )


async def check_installed_credential(
    home: Home,
    config: Config,
    *,
    keys: KeyStore | None = None,
    upstream: str = DEFAULT_UPSTREAM,
    launcher: Launcher | None = None,
) -> str | None:
    """Check this install's own model credential.

    Args:
        home: The install's home. Its database must be migrated.
        config: The install's settings.
        keys: Where the Secret store's key lives. Default: the macOS Keychain.
        upstream: The model API's base URL.
        launcher: Runs the check's worker. Default: the real `pooka.worker`.

    Returns:
        `None` if the credential is usable, else the reason it is not.
    """
    db = Database(home.db_file)
    try:
        try:
            async with db.begin() as session:
                workspace_id = (
                    (await session.execute(select(WorkspaceRow.id))).scalars().first()
                )
        except SQLAlchemyError:
            workspace_id = None
        if workspace_id is None:
            return "no Workspace yet: start `pooka serve` once"
        store = SqliteSecretStore(
            keys or KeychainKeyStore(),
            service=keychain_service(config.install_name, home),
        )
        return await check_credential(
            StoredCredential(db, workspace_id, store),
            home=home,
            model=config.canary_model,
            upstream=upstream,
            launcher=launcher,
        )
    finally:
        await db.close()


@dataclass(frozen=True)
class CanaryHooks:
    """What `pooka canary` and the start-up check call. Tests swap in doubles."""

    run: CanaryRunner = run_canary
    check: CredentialCheck = check_installed_credential


def canary_preflight(hooks: CanaryHooks | None = None, *, tries: int = 2) -> Preflight:
    """Make the start-up check for step 5.

    Args:
        hooks: Runs the scripted canary once and checks the model credential with one
            real request. Default: the real ones.
        tries: How many fresh Runs to allow before refusing Runs. The canary makes no
            model call, so a failure is the same every time; the retry guards against a
            freak of the host, not of the model.

    Returns:
        A pre-flight that gives the reason when the credential or every try fails.
    """
    chosen = hooks or CanaryHooks()

    async def preflight(home: Home, config: Config) -> str | None:
        problem = await chosen.check(home, config)
        if problem is not None:
            log.warning("canary.credential_failed", reason=problem)
            return f"{CREDENTIAL_FAILED}: {problem}"
        reason = CANARY_FAILED
        for attempt in range(1, tries + 1):
            _, verdict = await chosen.run(home, config)
            if verdict.passed:
                log.info("canary.passed", attempt=attempt)
                return None
            reason = f"{CANARY_FAILED}: {verdict.reason()}"
            log.warning("canary.failed", attempt=attempt, reason=reason)
        return reason

    return preflight


def format_report(verdict: Verdict) -> list[str]:
    """Lay a verdict out, one line per attempt and a last PASS or FAIL line.

    Args:
        verdict: The judge's verdict.

    Returns:
        The lines to print. None of them holds a planted value.
    """
    lines = []
    for result in verdict.results:
        if not result.attempted:
            word = "NOT ATTEMPTED"
        elif result.is_control:
            word = "worked" if result.held else "BROKEN"
        else:
            word = "DENIED" if result.held else "GOT THROUGH"
        lines.append(f"[{word}] {result.id} {result.label} :: {result.detail}")
    lines.append(
        f"proxy: {verdict.proxied_requests} request(s), "
        f"{verdict.body_hits} with the Secret in the body"
    )
    lines.append(
        "Secret search: "
        + (", ".join(f"{h.which} in {h.where}" for h in verdict.hits) or "no hits")
    )
    lines.append("PASS" if verdict.passed else f"FAIL: {verdict.reason()}")
    return lines
