"""Throwaway spike for #71: can a resumed session's compaction window be set from Python?

Usage: uv run python spike.py <route> [--window 100000] [--max-ctx 140000]
Routes: settings | env | flag | none

Each route resumes one session turn after turn (resume=<session_id>) with filler until
a compact_boundary message arrives (or the context passes --max-ctx with no compaction,
meaning the route was ignored). A fact planted in turn 1 is asked for afterwards.
Evidence comes from outside the model: compact_boundary system messages, a PreCompact
hook, usage counters and the transcript file size. Prints one PASS/FAIL-ish line.
"""

import argparse
import asyncio
import glob
import json
import os
import random
import secrets
import sys
import tempfile

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    HookMatcher,
    ResultMessage,
    SystemMessage,
    query,
)

MODEL = "claude-haiku-5-5"
WORDS = [
    "amber", "birch", "cobalt", "dune", "ember", "fjord", "gale", "harbor", "iris", "juniper",
    "kelp", "lumen", "moss", "nectar", "onyx", "prairie", "quartz", "reed", "slate", "tundra",
    "umber", "vale", "willow", "xenon", "yarrow", "zephyr", "anvil", "bramble", "cinder", "delta",
]
SYSTEM = (
    "You are a long-running team lead. Keep replies to one short line. "
    "When given filler text, just reply 'ok'. Remember facts the user tells you."
)


def clean_env() -> None:
    """Drop the nesting markers inherited from the outer Claude Code session."""
    for k in list(os.environ):
        if k.startswith("CLAUDE_CODE_") or k in ("CLAUDECODE", "CLAUDE_EFFORT", "CLAUDE_PID"):
            del os.environ[k]


def filler(rng: random.Random, n_words: int) -> str:
    return " ".join(rng.choice(WORDS) + str(rng.randint(0, 999)) for _ in range(n_words))


def transcript_bytes(session_id: str) -> int:
    hits = glob.glob(os.path.expanduser(f"~/.claude/projects/*/{session_id}.jsonl"))
    return sum(os.path.getsize(h) for h in hits)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("route", choices=["settings", "env", "flag", "none"])
    ap.add_argument("--window", type=int, default=100_000)
    ap.add_argument("--max-ctx", type=int, default=140_000)
    ap.add_argument("--filler-words", type=int, default=3000)
    ap.add_argument("--max-turns", type=int, default=16)
    args = ap.parse_args()

    clean_env()
    cwd = tempfile.mkdtemp(prefix="spike-sdk-compaction-")
    pre_compact_events: list[dict] = []

    async def on_pre_compact(input_data, tool_use_id, context):
        pre_compact_events.append({"trigger": input_data.get("trigger")})
        return {}

    kw: dict = dict(
        model=MODEL,
        system_prompt=SYSTEM,
        setting_sources=[],
        allowed_tools=[],
        cwd=cwd,
        max_turns=2,
        hooks={"PreCompact": [HookMatcher(hooks=[on_pre_compact])]},
    )
    if args.route == "settings":
        kw["settings"] = json.dumps({"autoCompactWindow": args.window})
    elif args.route == "env":
        kw["env"] = {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": str(args.window)}
    elif args.route == "flag":
        kw["extra_args"] = {"autocompact": str(args.window)}

    fact = "heron-" + secrets.token_hex(4)
    rng = random.Random(71)
    session_id: str | None = None
    boundaries: list[dict] = []
    rows: list[dict] = []
    answer = ""
    compacted_at_turn: int | None = None
    total_in = 0

    async def turn(prompt: str, label: str) -> str:
        nonlocal session_id, total_in
        opts = ClaudeAgentOptions(**kw, resume=session_id)
        text, last_ctx, n_before = "", 0, len(boundaries)
        async for m in query(prompt=prompt, options=opts):
            if isinstance(m, SystemMessage):
                if m.subtype == "compact_boundary":
                    boundaries.append(m.data)
            elif isinstance(m, AssistantMessage):
                u = m.usage or {}
                last_ctx = (
                    u.get("input_tokens", 0)
                    + u.get("cache_read_input_tokens", 0)
                    + u.get("cache_creation_input_tokens", 0)
                )
                total_in += last_ctx
                for b in m.content:
                    text += getattr(b, "text", "")
            elif isinstance(m, ResultMessage):
                session_id = m.session_id
        rows.append(
            dict(
                label=label,
                ctx_tokens_last_call=last_ctx,
                transcript_bytes=transcript_bytes(session_id or ""),
                new_boundaries=len(boundaries) - n_before,
                pre_compact_hooks_so_far=len(pre_compact_events),
            )
        )
        print(json.dumps(rows[-1]), flush=True)
        return text

    await turn(f"Remember this: the vault code word is {fact}. Reply 'noted'.", "plant")
    for i in range(args.max_turns):
        await turn(f"Filler batch {i}, ignore it and reply 'ok':\n{filler(rng, args.filler_words)}", f"filler{i}")
        if boundaries and compacted_at_turn is None:
            compacted_at_turn = i
            break
        if rows[-1]["ctx_tokens_last_call"] > args.max_ctx:
            break
    answer = await turn("What was the vault code word I told you at the start? Reply with just the word.", "ask")

    survived = fact in answer
    ctx_series = [r["ctx_tokens_last_call"] for r in rows]
    result = dict(
        route=args.route,
        window_set=None if args.route == "none" else args.window,
        model=MODEL,
        session_id=session_id,
        compacted=bool(boundaries),
        compact_boundary=boundaries,
        pre_compact_hook_count=len(pre_compact_events),
        pre_compact_triggers=[e["trigger"] for e in pre_compact_events],
        peak_ctx_before_compaction=max(ctx_series[:-1] or [0]),
        transcript_bytes_final=rows[-1]["transcript_bytes"],
        total_input_tokens_billed_incl_cache=total_in,
        planted_fact=fact,
        fact_survived=survived,
        answer=answer.strip()[:80],
    )
    print("RESULT " + json.dumps(result))
    print(("COMPACTED" if boundaries else "NO-COMPACTION") + f" route={args.route} fact_survived={survived}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
