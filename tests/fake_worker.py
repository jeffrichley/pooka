"""A stand-in for `pooka-run` that plays a scripted event stream.

Run as `python fake_worker.py <scenario.json>`. It reads the RunSpec from stdin like the
real worker, then plays the scenario: it prints each of `events` as a JSON line, and then
behaves as `end` says. Standard library only, so it starts under an empty environment.
"""

import json
import os
import signal
import sys
import time
from pathlib import Path


def emit(event: dict) -> None:
    print(json.dumps(event), flush=True)


def main() -> None:
    spec = json.loads(sys.stdin.read())
    scenario = json.loads(Path(sys.argv[1]).read_text())
    marker = scenario.get("marker")
    if marker:
        Path(marker).write_text("started")
    if scenario.get("dump_env"):
        emit({"type": "message", "role": "system", "data": {"env": dict(os.environ)}})
    if scenario.get("echo_spec"):
        shown = {k: v for k, v in spec.items() if k != "proxy_token"}
        emit({"type": "message", "role": "system", "data": {"spec": shown}})
    for event in scenario.get("events", []):
        emit(event)
    if scenario.get("noise"):
        print("this is not an event", flush=True)
    end = scenario.get("end", "exit")
    if end == "exit":
        sys.exit(scenario.get("exit_code", 0))
    if end == "crash":
        os.kill(os.getpid(), signal.SIGKILL)
    if end == "hang":
        if scenario.get("on_sigint") == "exit":
            signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
        elif scenario.get("on_sigint") == "ignore":
            signal.signal(signal.SIGINT, signal.SIG_IGN)
        if scenario.get("on_sigterm") == "ignore":
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        while True:
            time.sleep(0.05)


main()
