# v0 Runs on the host, confined, not in containers

In v0 every Run, including a Code Team's Implementer running tests and builds, works on the host filesystem the way Pooka itself does, not inside a container. Each Team gets its own directory; a Run is confined to it by the agent runtime's own sandbox (OS-level file and network limits) where that works; the database and the Secret store sit outside every Team's directory, and credentials go only to Tool packs, never into a Run's environment. We chose this over containers per Run (depot's pinned sandbox image) or tools executed in a container while the agent runs on the host, because containers add an image, a lifecycle and a path for core tools and credentials into the box, and v0 should prove the Team model first.

## Consequences

- A Run that escapes its confinement can read whatever the host user can. That is v0's accepted risk, written down here, and the reason containers come back later: "Run in image X" as a generic per-Agent option, not anything about software. In v0 Pooka also runs as the owner's own OS user, so "whatever the host user can" means the owner's files; a dedicated OS user for Pooka is deferred.
- Guarding narrower doors than the host itself buys nothing, so the Code Team's GitHub App gets `workflows` permission and the Reviewer checks CI integrity as part of its normal review, with no pre-PR review.
- Where a Team's directory lives, and keeping the database and Secret store out of reach, is Install and run's to settle; whether the runtime's sandbox holds is Architecture and stack's.

Amended by ADR 0009: the sandbox confines only the shell, so confinement is layered and its limits are named there.
