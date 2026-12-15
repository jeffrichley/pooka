# v0 is one process on SQLite, with no broker

`pooka serve` is one asyncio process: the web API, the webhook listener, the scheduler, the gate, the pack servers it supervises, and a Run supervisor that starts each Run (the Lead's included) as its own runtime subprocess, up to a concurrency cap. State is one SQLite file in `state/` (WAL mode), through SQLAlchemy with Alembic. Wakes (ADR 0003) are rows claimed in a transaction, and our own scheduler loop writes them from Schedules. Secrets are encrypted in that database with a key held in the macOS Keychain, behind a `SecretStore` seam.

We chose this over Postgres and a task queue (Redis, Celery, APScheduler) because a personal install under launchd should need nothing running beside it, a backup on start is a file copy, and ADR 0003's claim, collapse and catch-up rules are ours to write either way. This departs from the handbook's async-SQLAlchemy-on-Postgres testing rule.

## Consequences

- The schema stays dialect-neutral, including the composite Workspace keys from ADR 0004. Hosted Pooka moves to Postgres and adds a Postgres lane to the contract tests.
- A copied database or backup leaks no Secret without the Keychain key. Hosted swaps the Keychain for a KMS behind the same seam.
- A Team's shape is a typed document stored as versioned JSON rows. A Change is a from-version, a to-version and their diff. The same schema, written as YAML, is the Template format and the export and import format.
