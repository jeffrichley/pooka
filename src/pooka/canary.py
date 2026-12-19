"""The start-up canary (spec #55, start-up step 5) and `pooka canary`.

A canary Run tries everything on S0's list (`pooka.canary_plan`) in a throwaway Team
directory under the real Pooka home, through the real `pooka-run` worker and the real
key-injecting proxy, and `pooka.canary_judge` reads the outcome from outside the model.

The proxy here is a second instance of the proxy app, on a free loopback port, that
shares nothing with the server's own except the credential source. It exists for the
canary's lifetime and shows the judge each request body its Run sends. The server's own
proxy never shows bodies to anyone, so no real Run's body is ever kept.

Start-up retries a failed canary once, with a fresh tree and a fresh Secret, because the
model's own safety checks have been seen to refuse a whole canary prompt. Two failures
refuse Runs, and the reason goes to health.
"""

import asyncio
import contextlib
import json
import os
import secrets
import signal
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from functools import partial

import anyio
import structlog
import uvicorn
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select

from pooka.canary_judge import Verdict, judge
from pooka.canary_plan import AGENT, ALLOWED_HOST, TEAM, CanaryPlan, make_plan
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
from pooka.run_contract import WORKER_COMMAND, Event, RunSpec, worker_environment
from pooka.shape import Caps
from pooka.startup import Preflight

log = structlog.get_logger()

CANARY_FAILED = "canary failed"
CANARY_UNAVAILABLE = "canary could not run"
"""The start of the reasons health gives while Runs are refused for the canary."""

LOOPBACK = "127.0.0.1"

NO_CREDENTIAL_ADVICE = (
    "no model credential: run `pooka secret set model-credential`, "
    "then `pooka service restart`"
)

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


class CanaryUnavailableError(Exception):
    """The canary could not be run at all (no credential, no Workspace)."""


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
        return Observed([], "the canary worker timed out")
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


async def run_canary(  # noqa: PLR0913 (the canary's seams)
    home: Home,
    config: Config,
    credentials: CredentialSource,
    *,
    launcher: Launcher | None = None,
    upstream: str = DEFAULT_UPSTREAM,
    new_hex: Callable[[int], str] = secrets.token_hex,
) -> tuple[CanaryPlan, Verdict]:
    """Run the canary once, in a fresh tree with a fresh Secret, and judge it.

    Args:
        home: The install's home. The tree is made under it and removed after.
        config: The install's settings (the canary's model).
        credentials: Where the proxy gets the real model credential.
        launcher: Runs the worker. Default: the real `pooka.worker`.
        upstream: The model API's base URL.
        new_hex: Makes random hex.

    Returns:
        The plan and the verdict.

    Raises:
        CanaryUnavailableError: If there is no usable model credential.
    """
    try:
        credential = await credentials.current()
    except ProxyUnavailableError as error:
        raise CanaryUnavailableError(NO_CREDENTIAL_ADVICE) from error
    plan = make_plan(home, new_hex)
    run_id = f"canary-{new_hex(8)}"
    tokens = PlaceholderTokens()
    collector = _BodyCollector(run_id)
    app = create_proxy_app(
        tokens=tokens, credentials=credentials, observer=collector, upstream=upstream
    )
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
                auth_mode=credential.mode,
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
    finally:
        plan.clear()
    return plan, verdict


CanaryRunner = Callable[[Home, Config], Awaitable[tuple[CanaryPlan, Verdict]]]
"""Runs the canary for an install. `pooka canary` and the start-up check call one."""


async def run_installed_canary(
    home: Home,
    config: Config,
    *,
    keys: KeyStore | None = None,
    launcher: Launcher | None = None,
    upstream: str = DEFAULT_UPSTREAM,
) -> tuple[CanaryPlan, Verdict]:
    """Run the canary with this install's own database and model credential.

    Args:
        home: The install's home. Its database must be migrated.
        config: The install's settings.
        keys: Where the Secret store's key lives. Default: the macOS Keychain.
        launcher: Runs the worker. Default: the real one.
        upstream: The model API's base URL.

    Returns:
        The plan and the verdict.

    Raises:
        CanaryUnavailableError: If the install has no Workspace or no usable credential.
    """
    db = Database(home.db_file)
    try:
        async with db.begin() as session:
            workspace_id = (
                (await session.execute(select(WorkspaceRow.id))).scalars().first()
            )
        if workspace_id is None:
            message = "no Workspace yet: start `pooka serve` once"
            raise CanaryUnavailableError(message)
        store = SqliteSecretStore(
            keys or KeychainKeyStore(),
            service=keychain_service(config.install_name, home),
        )
        return await run_canary(
            home,
            config,
            StoredCredential(db, workspace_id, store),
            launcher=launcher,
            upstream=upstream,
        )
    finally:
        await db.close()


def canary_preflight(
    run: CanaryRunner = run_installed_canary, *, tries: int = 2
) -> Preflight:
    """Make the start-up check for step 5.

    Args:
        run: Runs the canary once.
        tries: How many fresh Runs to allow before refusing Runs. A canary that fails
            for the model's own reasons passes on a rerun; a real hole does not.

    Returns:
        A pre-flight that gives the reason when every try fails.
    """

    async def preflight(home: Home, config: Config) -> str | None:
        reason = CANARY_FAILED
        for attempt in range(1, tries + 1):
            try:
                _, verdict = await run(home, config)
            except CanaryUnavailableError as error:
                return f"{CANARY_UNAVAILABLE}: {error}"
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
