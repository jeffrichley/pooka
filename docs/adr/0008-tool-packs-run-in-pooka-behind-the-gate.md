# Tool packs run inside Pooka, and a Run reaches them only through the gate

Every Tool pack's MCP server is started and kept running by `pooka serve`, holding its own Secrets. A Run never starts a pack. It gets one localhost MCP endpoint, the gate, with a token for that Run only. The gate lists only the tools granted to that Agent and logs every call. It holds a call to a tool on the Hard line as a Decision instead of forwarding it. On approval it sends that same stored call to the pack, long after the Run has ended. We chose this over the runtime's default, where each Run starts its packs as its own child processes, for three reasons. Credentials would have to enter the Run's process tree. The Hard line would be a hook inside the Run, the very thing we are trying to limit. And an approved call would have no pack left to run it once the Run ended.

## Consequences

- Every tool call has one lifecycle the core owns: requested, then held or forwarded, then approved or rejected, then run, then its outcome (`delivered`, `accepted` or `failed`, with evidence). That is the basis for the Run record and for observability.
- Grants are enforced by what the gate shows a Run, not by instructions: a tool the Agent isn't granted doesn't exist for that Run.
- A pack may hold several Secrets and should use the narrowest scope for each tool, such as a read-only token for read tools. The core doesn't check this.
- Pooka's own app tools (ADR 0002) go through the same gate, so the app and the tools stay one path.
- A token dies when its Run ends, so a leaked gate URL is useless.
