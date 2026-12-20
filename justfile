# Windows uses PowerShell, Unix-like systems use sh
set windows-shell := ["pwsh.exe", "-NoLogo", "-Command"]
set shell := ["sh", "-cu"]

# `just check` is the gate. People, agents and CI run this one recipe, in this order,
# and each step fails the whole. The workflow names no tool this file does not, which is
# what makes green here mean green in CI.
check: lint format-check typecheck vulture migrations test web-check web-e2e

# The auto-fixing half of the gate.
fix: lint-fix format web-fix

# One shared .venv at the repo root.
sync:
    uv sync --group dev
    cd web && npm ci --no-audit --no-fund

# --- The gate's Python steps ------------------------------------------------------

lint:
    uv run ruff check

lint-fix:
    uv run ruff check --fix

format:
    uv run ruff format

format-check:
    uv run ruff format --check

typecheck:
    uv run mypy

vulture:
    uv run vulture

# The migrations apply from an empty database, and the models match them.
migrations:
    #!/usr/bin/env sh
    set -eu
    dir="$(mktemp -d)"
    trap 'rm -rf "$dir"' EXIT
    export POOKA_DB_URL="sqlite:///$dir/check.db"
    uv run alembic upgrade head
    uv run alembic check

# The whole suite, with the coverage floor. A single file is `uv run pytest tests/x.py`,
# which measures nothing and so can never fail on the floor. Four workers, not `auto`:
# each builds its own session fixtures, and one per core swamps a big machine.
test:
    uv run pytest -q -n 4 --cov --cov-report=term

# --- The gate's web app steps (web/, ADR 0010) -----------------------------------

# Install from the lock, check the generated API types against the server's OpenAPI,
# lint, format-check, type-check, test, then build the app.
web-check: web-install web-types-check
    cd web && npm run lint
    cd web && npm run format:check
    cd web && npm run typecheck
    cd web && npm test
    just web-build

# The gallery in a real browser (Chromium): every section at 390px and 1280px, light and
# dark. It fails on a console error, a sideways-scrolling document or a serious axe
# violation. A fresh machine needs `cd web && npx playwright install chromium` once.
web-e2e: web-build
    cd web && npm run e2e

web-install:
    cd web && npm ci --no-audit --no-fund

# Build the app into src/pooka/web_dist/, which `pooka serve` serves and the wheel ships.
web-build:
    cd web && npm run build

# The generated types differ from what the server's OpenAPI makes: fail.
web-types-check:
    #!/usr/bin/env sh
    set -eu
    dir="$(mktemp -d)"
    trap 'rm -rf "$dir"' EXIT
    uv run python tools/export_openapi.py "$dir/openapi.json"
    cd web
    npm run --silent api -- "$dir/openapi.json" -o "$dir/schema.ts"
    diff src/api/schema.ts "$dir/schema.ts" || { echo "web/src/api/schema.ts is stale: run just web-types"; exit 1; }

# Rewrite web/src/api/schema.ts from the server's OpenAPI, after an API change.
web-types:
    #!/usr/bin/env sh
    set -eu
    dir="$(mktemp -d)"
    trap 'rm -rf "$dir"' EXIT
    uv run python tools/export_openapi.py "$dir/openapi.json"
    cd web && npm run --silent api -- "$dir/openapi.json" -o src/api/schema.ts

web-fix:
    cd web && npm run lint -- --fix
    cd web && npm run format

# The app's dev server, proxying /api to a dev install (POOKA_DEV_URL, default :8430).
web-dev:
    cd web && npm run dev

# --- Not the gate -----------------------------------------------------------------

# The suite five times over, shuffled, to find flakes before a run does.
stress count="5":
    uv run pytest -q -n 4 --count={{count}} --junitxml=stress-report.xml

# The commit hooks: the fast checks before a commit, the message convention on it.
install-hooks:
    uv run pre-commit install
    uv run pre-commit install --hook-type commit-msg

# The wayfinder map's takeable tickets, in map order. `--all` adds blocked and claimed ones.
frontier *args:
    @sh tools/frontier.sh {{args}}
