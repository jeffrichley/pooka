# SDK compaction: can a resumed Lead session's compaction be controlled from Python

Spike for #71 (parent #54). Throwaway branch `research/spike-sdk-compaction`, never merged. Run 2026-12-18.

## Answer

Yes. All three routes set the compaction window from Python with `setting_sources=[]`, and each one made a resumed session compact at the size the window implies. No fallback is needed for control. The fallback (Lead starts every session fresh and relies on Recall, S5) is still the answer if the owner prefers not to depend on compaction at all.

## Versions

- `claude-agent-sdk` (Python) 0.2.199, from PyPI via `uv`.
- Claude Code CLI 2.1.352 (the copy bundled in the SDK wheel; the machine's own `claude` is the same version).
- Model: `claude-haiku-5-5` (cheapest model that exercises compaction; it has a native 1M window, so its default is far above what the spike could afford to reach).
- Auth: the logged-in `claude` CLI (claude.ai login). No API key. Nesting inside an outer Claude Code session was handled by dropping the `CLAUDECODE` and `CLAUDE_CODE_*` variables from the spike process before the SDK started.

## What the docs say

Primary sources: Claude Code settings reference (`autoCompactWindow`), env-vars (`CLAUDE_CODE_AUTO_COMPACT_WINDOW`), CLI reference (`--autocompact`, needs CLI 2.1.221 or later), model-config ("Set the auto-compact window"), Agent SDK Python reference.

- The window is a token count of 100000 or more, capped at the model's context window. A bare number below 1000 means thousands on the flag but literal tokens in the env var.
- Precedence per the docs: env var, then the flag, then the setting. The flag overrides every settings scope.
- Default for current 1M-window models (Haiku 5.5, Sonnet 5 and later, Fable, Opus 4.7 and later): `auto`, 400K, which compacts at about 367K tokens.
- The Python SDK has no typed `auto_compact_window` option (the TypeScript SDK does, per `docs/research/agent-runtime.md` on `research/agent-runtime`). That is true, and it does not matter: the Python `settings`, `env` and `extra_args` options reach the CLI and carry the value.
- The SDK source (`subprocess_cli.py`) passes `settings` as `--settings <json>`, `env` into the child environment, and every `extra_args` entry as `--<flag> <value>`.

## Routes tested

Each run: one session, `resume=<session_id>` on every turn, a fact planted in turn 1, about 14K tokens of random-word filler per turn, window set to 100000 (the minimum the docs allow). Evidence is from outside the model: a `compact_boundary` system message in the stream, a `PreCompact` hook callback, and the transcript file.

| Route | Python | Result | Evidence |
| --- | --- | --- | --- |
| Inline settings | `settings=json.dumps({"autoCompactWindow": 100000})` | works | boundary + PreCompact (auto) at 66,283 tokens |
| Env var | `env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "100000"}` | works | boundary + PreCompact (auto) at 66,616 tokens |
| CLI flag | `extra_args={"autocompact": "100k"}` (the run used `"100000"`) | works | boundary + PreCompact (auto) at 66,703 tokens |
| Control, no route | none | no compaction up to 87,516 tokens | 0 boundaries, 0 hooks; default is about 367K |

No route errored, and none was ignored. The control shows the early compaction comes from the route and not from a default. Every route compacted at about 67K tokens for a 100K window, so the trigger is the window minus a roughly 33K reserve (the docs give the same shape: 400K window, about 367K trigger).

Not tested: values below 100000 (the docs say they are raised to the minimum), and the precedence order between routes.

## Size at compaction (starting number for "resumed session starts over at a size limit")

Window 100000, this setup (about 16.8K tokens of fixed overhead: system prompt and tool definitions, even with `allowed_tools=[]`):

- Context at the compacting request: about 66.3K to 66.7K tokens (`pre_tokens` in the boundary message), shrinking to 11.1K to 11.4K after (`post_tokens`).
- Transcript file just before the compacting turn: about 337K bytes (4 turns resumed after the plant). Right after: 575K to 592K bytes. The transcript is append-only, so the file grows across compaction; bytes per token is about 5 before the boundary.
- Rule of thumb: compaction fires at roughly `window - 33K` tokens. Bytes depend heavily on content (random-word filler is token-dense, real Run output will differ), so the token count is the number to use, not the byte count.
- Docs mention `CLAUDE_CODE_TRANSCRIPT_LOCAL_GC=1`, which drops pre-compaction history from the transcript file once it passes 5 MB, if file growth matters. Not tested.

## Fact survival

The random code word planted in turn 1 was returned correctly after compaction in all three routes (and in the control, where nothing compacted). The summary kept it. Caveat: it was a short, explicit, single fact in a stream of obvious junk; this is the easy case. It says compaction does not simply drop the oldest turns, not that it keeps everything a Lead needs. Anything that must not be lost should live in Records, not only in the session.

## Cost

Four runs total about 1.24M input tokens counted across calls (most of it cache reads), well under the 1.5M cap. A default-window run was skipped: reaching about 367K tokens at roughly 14K per turn means about 26 resumed turns averaging about 190K context each, around 5M input tokens, over the cap. The documented default (400K window, trigger near 367K) stands in for it.

## What changes in the specs

- The Lead can resume sessions and bound them: set `autoCompactWindow` through the inline `settings` option. Recommended over the env var because it travels with the options object and stays out of the parent environment (the Run environment is minimal by design, ADR 0009). The flag works too.
- Pick the window as a product number, not a default. With 100K the Lead compacts at about 67K tokens; the "start over at a size limit" rule can use a limit at or above the compaction point so a resumed session never grows without a summary.
- Pin the CLI with the SDK and re-run this spike on upgrades. The setting names come from the CLI version; the flag needs 2.1.221 or later, per-model `modelSettings` needs 2.1.288 or later.
- Fallback if this ever breaks (version drift, setting renamed): Lead starts every session fresh and relies on Recall (S5). Nothing here forces that.

## Reproduce

`spikes/sdk-compaction/spike.py` on this branch: `uv run python spike.py {settings|env|flag|none}`. Prints one line per turn and ends with `COMPACTED route=... fact_survived=...` or `NO-COMPACTION ...`. Run from the spike directory; it drives its own scratch `cwd` under the system temp directory.
