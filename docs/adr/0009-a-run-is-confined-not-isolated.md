# A Run is confined by permission rules and the sandbox, not isolated

This amends ADR 0005. The agent runtime's sandbox confines only the shell tool and the programs it starts. The runtime's own file tools are limited only by permission rules, and its docs say the sandbox is not a security boundary. So a v0 Run is confined in layers:

- **File tools:** no settings are loaded from disk. Read and edit deny rules cover Pooka's `state/` and `runtime/` folders and the usual credential folders. Reads and writes outside the working directory are blocked, and the working directory is the Team's directory.
- **Shell:** the sandbox is on and fails closed. Unsandboxed retries are off, nothing is excluded, reads of `state/` are denied, and network access is a strict allowlist per Agent. An Agent with no shell grant gets no shell tool at all.
- **Environment:** a Run starts with a minimal environment. The model API key reaches the runtime only through a key-injecting proxy inside `pooka serve`. On a plan login, the plan token is the only secret passed.
- **Canary:** on start, a canary Run tries to read `state/`. If the read succeeds, `pooka serve` refuses to start Runs.

We chose layered confinement over a separate OS user or containers in v0, for ADR 0005's reasons.

## Consequences

- The accepted risk is now precise: a program the shell runs inside the sandbox can't read `state/`, but anything that gets around the runtime's rules can read whatever the owner's user can. A dedicated OS user or containers ("Run in image X") remain the later fix.
- Each Agent's runtime folder (`~/.pooka/runtime/<team>/<agent>/`, the runtime's config dir) holds its sessions. It sits outside the Team's directory, so an Agent can't read or edit its own history.
- Tool pack servers run outside the sandbox by design (ADR 0008), with the owner's access. A pack is trusted code.
