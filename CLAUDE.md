# pooka

Pooka: a small team of AI agents you own. It does recurring work while you're away and only comes to you when there's a decision to make. Open source, self-hosted.

Runs per the handbook (`jeffrichley/handbook`); where this file differs, this file wins.

Before changing the gate or project setup (`pyproject.toml`, `justfile`, hooks, CI), read the handbook's `python-standard.md`. The rules below are this project's own, or word-for-word copies of handbook rules an agent needs every session.

- This repo is public. Don't quote outside reference material (video transcripts, sales pages) at length, and don't commit video frames or screenshots of it. Summarize ideas in your own words and cite the source by title or URL. Keep personal details generic: no family, own shops, assistant or machine names in code, docs, issues or tests.
- Ticket start: a ticket is worked only once claimed. Claim it on GitHub before any work, with `gh issue edit <issue> --add-assignee jeffrichley`; under `/implement-spec`, the coordinator claims each ticket before its implementer starts. Already assigned to someone else? Stop and ask. Then branch off main (under `/implement-spec`, off the integration branch).
- Ticket done: verify before anything leaves the machine: `just check` green, every acceptance criterion checked against what was built, and the code-review skill run over the branch with its findings fixed or reported. Then push and open a PR for Jeff to review that closes the ticket with a Conventional Commits title (`fix: ...`), and wait for its checks with `gh pr checks <pr> --watch`; on "no checks reported", run it again. A job still queued after five minutes has a stuck runner: recreate it as the handbook's `infrastructure.md` says, then watch again. Checks red: fix, push, watch again. Checks green: stop and report the PR with its full URL, so Jeff can click straight to it. Merging is Jeff's, or an agent's on his chat instruction naming the PR. Under `/implement-spec`, a ticket ends pushed on its own branch and merged into the integration branch; the PR, the code-review skill and the checks run once, on the integration branch.
- Waiting: wait in the foreground under a hard time limit: `timeout <secs> <cmd>` (`gtimeout` on macOS, from `brew install coreutils`), `gh pr checks <pr> --watch --fail-fast`, or `wait <pid>` on a process you started. A background wait carries a timeout too; prefer the harness's background-task notification to a hand-rolled polling loop. When any wait ends, check its result instead of assuming it. Never poll with `pgrep -f`/`pkill -f` on a pattern: it matches the waiting shell's own command line, so the loop never ends and outlives its agent.
- The clock is injected. Code in `src/` never reads the system clock (ruff bans it); it takes a `pooka.clock.Clock`. `SystemClock` in `src/pooka/clock.py` is the one wiring point.
- Coding standards: `CODING_STANDARDS.md`, read when reviewing a diff. Test rules: `tests/CLAUDE.md`.

## Running it

Set up once with `just sync` and `just install-hooks`. `just check` is the gate. The CLI always runs as `uv run pooka <cmd>`; `uv run pooka --help` lists the commands. `uv run pooka init --home <dir>` makes a throwaway install.

The web app is `web/` (ADR 0010). `just web-build` builds it into `src/pooka/web_dist/` (gitignored), which `pooka serve` serves at `/`; `just web-dev` runs Vite against a dev install. `just web-e2e` (part of `just check`) drives the `/gallery` route in Chromium; install the browser once with `cd web && npx playwright install chromium`. After an API change, `just web-types` rewrites `web/src/api/schema.ts`; `just check` fails when it is stale.

## Overrides of the handbook

- Python ≥3.13, not ≥3.11.
- CI runs on GitHub-hosted runners (public repo; handbook `infrastructure.md`).
- No gitleaks hook or CI scan yet (the handbook lists it as worth taking, not standard).
- Database tests use a fresh SQLite file per test, not Postgres (ADR 0011): the `db` fixture copies a template migrated once per session. `just check` also runs `alembic upgrade` from empty and `alembic check` (`just migrations`).

## Agent skills

### Issue tracker

GitHub Issues on `jeffrichley/pooka`, via `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` + `docs/adr/` at the root, created lazily. See `docs/agents/domain.md`.
