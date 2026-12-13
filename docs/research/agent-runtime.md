# Agent runtime: what runs each Agent

Research for wayfinder ticket #7 (map #2). Researched 2026-12-13 against primary sources only (Anthropic docs and terms, MCP spec, LiteLLM and OpenRouter docs). Every fact carries its URL. "Unverified" marks anything I could not confirm from a primary page.

Words follow `GLOSSARY.md`: Team, Agent, Template, Decision, Person.

## Question

What runs each Agent? Compare headless Claude Code, the Claude Agent SDK, and a thin harness over a model API (direct or via a router) on: per-Agent model, system prompt, tools and context; unattended scheduled runs; subscription vs API-key auth and what the terms allow now and for later hosting; spend and time caps; per-run transcript; a tiered model stack; MCP tool packs.

## Recommendation (short)

**v0 runs each Agent through the Claude Agent SDK (Python), behind an `AgentRuntime` seam, authenticated with a Console API key by default.**

- The seam takes an immutable Agent spec (model, system prompt, tool packs, limits) plus a task, and yields a typed event stream and one final `RunResult` (status, cost, turns, transcript reference). Nothing outside the adapter imports the SDK.
- Adapter 1 (v0): Agent SDK. Adapter 2 (later, only if needed): a thin Messages API harness, for non-Claude models and for hosting. A `claude -p` subprocess adapter is a cheap fallback because the SDK drives the same binary.
- Claude-only in v0 (the tiered stack is Claude tiers). Non-Claude models are explicitly out of the v0 adapter.
- Subscription auth (`CLAUDE_CODE_OAUTH_TOKEN`) is an opt-in config value for the self-hosting Person running their own agents, not the default and not something Pooka stores for others. See "Auth and terms" and the open decisions.

## Comparison

| | Headless Claude Code (`claude -p`) | Claude Agent SDK (Python) | Thin harness over Messages API (direct or router) |
|---|---|---|---|
| What it is | The CLI run non-interactively | A library that spawns and supervises the same CLI as a subprocess | Your own loop (or the SDK `tool_runner`) calling `POST /v1/messages` |
| Model per Agent | `--model` / settings | `model`, `fallback_model`; per-subagent `AgentDefinition.model` | You pick per request; any Claude ID |
| Non-Claude models | Not supported through any gateway | Same | Yes, via router (LiteLLM, OpenRouter) |
| System prompt | `--system-prompt` replaces; `--append-system-prompt` adds | `system_prompt` string, preset or file | Fully yours |
| Tools | Built-in file/shell tools, `--allowedTools`, MCP | `allowed_tools`, `disallowed_tools`, in-process custom tools, hooks, `can_use_tool` | Only what you implement |
| MCP packs | `--mcp-config`, `.mcp.json` | `mcp_servers`: stdio, http, sse, in-process; per-subagent `mcpServers` | API MCP connector (remote servers only, beta) or your own MCP client |
| Context handling | Auto-compaction built in | Same; settings control the window | You build it: server-side compaction and context editing (betas) |
| Unattended | `--permission-prompts none`, `dontAsk`, `--bare` | Same plus programmatic permission callbacks | Nothing to disable; you gate every tool |
| Spend cap | `--max-budget-usd` (client estimate) | `max_budget_usd`, `max_turns` | Your own counter; workspace limits server-side |
| Time cap | None built in (supervise the process) | None built in | Yours |
| Transcript | JSONL on disk; `stream-json` events | Same JSONL; `SessionStore` mirror to S3/Redis/Postgres | Yours |
| Subscription auth | Yes (own use) | Yes (own use, see terms) | No: API key only |
| Moving parts | One process | One subprocess per session, ~1 GiB RAM each | Smallest runtime, largest build |

## Facts by criterion

### Per-Agent model, prompt, tools, context

- Current Claude models, IDs and list prices per million tokens (input/output): `claude-fable-5-2` $8/$40, `claude-opus-5-5` $4/$20, `claude-sonnet-5-5` $2/$10, `claude-haiku-5-5` from $0.10/$0.50; all 1M context, 128K max output. Fable is pitched at demanding long-horizon agentic work, Haiku at high-volume simple tasks. https://platform.claude.com/docs/en/models/overview
- SDK options relevant to an Agent spec: `model`, `fallback_model`, `system_prompt`, `max_turns`, `max_budget_usd`, `mcp_servers`, `allowed_tools`, `disallowed_tools`, `permission_mode`, `hooks`, `agents`, `env`, `cwd`, `resume`, `setting_sources`. https://code.claude.com/docs/en/agent-sdk/python
- A lead can spawn subagents, each with its own prompt, tool list, MCP servers, `maxTurns`, effort and `model` (aliases `fable`, `opus`, `sonnet`, `haiku`, a full ID, or `inherit`). That maps directly to "strong model leads, cheaper ones do". Subagents start with fresh context; only the final message returns to the parent. https://code.claude.com/docs/en/agent-sdk/subagents
- `claude -p` and SDK sessions use an auto-compaction window Anthropic tunes per model unless you set one. https://code.claude.com/docs/en/headless
- On the raw API, compaction is a beta you wire in: on-demand (`compact-2026-09-04`) or at a token threshold (`compact-2026-01-12` in `context_management`; the tool runner sends the summary back for you), plus rule-based context editing. https://platform.claude.com/docs/en/build-with-claude/compaction and https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-runner
- The SDK ships software-shaped defaults (shell and file tools, CLAUDE.md and skills loaded from disk, git status in the default prompt). `setting_sources=[]` skips filesystem settings; a replaced system prompt drops the git snapshot; `disallowed_tools` removes tools by name. https://code.claude.com/docs/en/agent-sdk/python and https://code.claude.com/docs/en/headless

### MCP tool packs

- MCP is a JSON-RPC protocol between hosts, clients and servers; servers offer tools, resources and prompts. Current spec revision 2025-11-25. https://modelcontextprotocol.io/specification/2025-11-25
- SDK accepts stdio servers, http and sse servers (headers for auth), and in-process SDK servers (your Python functions exposed as MCP tools). Tool names are `mcp__<server>__<tool>`; `allowed_tools` takes `mcp__server__*`. Per-Agent scoping: `AgentDefinition.mcpServers`, plus `disallowedTools` patterns like `mcp__server__*`. https://code.claude.com/docs/en/agent-sdk/mcp and https://code.claude.com/docs/en/agent-sdk/subagents
- The SDK does not run an interactive OAuth flow. A server needing OAuth shows `needs-auth` or `failed`; you complete OAuth yourself and pass the token in `headers`. This feeds the open "Secrets" item on the map. https://code.claude.com/docs/en/agent-sdk/mcp
- Tool results over 25,000 tokens are spilled to a file (`MAX_MCP_OUTPUT_TOKENS` changes it). Tool search defers tool definitions when many are configured. https://code.claude.com/docs/en/agent-sdk/mcp
- Messages API MCP connector: remote servers only, beta header `mcp-client-2025-11-20`, not ZDR-eligible. Local stdio packs would need your own MCP client in a harness. https://platform.claude.com/docs/en/agents-and-tools/mcp-connector
- Pooka-owned tools (for example "raise a Decision") can be in-process SDK MCP tools, so Pooka's own abilities use the same plug-in path as any pack. https://code.claude.com/docs/en/agent-sdk/mcp

### Unattended, scheduled runs

- `claude -p` exits 0 on success, non-zero on failure; `--output-format stream-json` emits newline-delimited events including `system/init` (model, tools, MCP status), `api_retry`, and a final `result` message. https://code.claude.com/docs/en/headless
- Since Claude Code v2.1.302, `-p` starts in manual permission mode when nothing sets one, and a call needing approval is denied. For schedules: `--permission-prompts none`, `dontAsk`, or explicit `allowedTools`. https://code.claude.com/docs/en/headless
- `--bare` skips hooks, skills, CLAUDE.md and auto-discovered MCP; Anthropic recommends it for scripted calls and says it will become the default for `-p`. Bare mode does not read `CLAUDE_CODE_OAUTH_TOKEN`; it needs `ANTHROPIC_API_KEY` or `apiKeyHelper`. SDK hook callbacks also do not run in bare mode. https://code.claude.com/docs/en/headless
- A permission prompt inside an SDK run is handled in-loop and does not end the call. That is a natural hook for Decisions, but a run parked for hours holds a subprocess; the alternative is to deny, end the run, record a Decision, and `resume` the session after the Person answers. https://code.claude.com/docs/en/agent-sdk/sessions
- Ephemeral pattern: one container (or process) per run, read the task from the environment, call the SDK, exit. Python 3.10+, bundled CLI binary pinned to the SDK version, about 1 GiB RAM, 1 CPU and 5 GiB disk per agent as a starting point; token cost dominates infrastructure cost. https://code.claude.com/docs/en/agent-sdk/hosting
- Auth expiry matters for unattended work: a stored subscription login ends on a date (`claude auth status --text` shows it) and requests then fail; a `setup-token` is valid one year. https://code.claude.com/docs/en/authentication

### Spend and time caps

- `max_budget_usd` stops a query when the client-side estimate reaches the value, counts subagent spend, and ends with `error_max_budget_usd`. The estimate can overshoot, comes from a price table bundled at build time, excludes spend restored from a resumed session, and Anthropic says not to base financial decisions on it. https://code.claude.com/docs/en/agent-sdk/python and https://code.claude.com/docs/en/agent-sdk/cost-tracking
- `max_turns` bounds turns; subagent depth and concurrency are bounded by `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` (default 3) and `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`. https://code.claude.com/docs/en/agent-sdk/subagents
- Known gap: no top-level session timeout and no per-subagent wall-clock deadline. Time caps must come from the supervisor. On SIGTERM the CLI exits 143 with the turn unfinished and no result; SIGINT (or SDK `interrupt()`) ends the turn cleanly first. https://code.claude.com/docs/en/agent-sdk/hosting and https://code.claude.com/docs/en/headless
- Server-side hard caps exist only on API-key auth: Console workspaces take a monthly spend limit and per-model rate limits per workspace. https://platform.claude.com/docs/en/manage-claude/workspaces
- A router adds per-Agent hard caps: LiteLLM virtual keys take `max_budget`, `budget_duration`, `soft_budget`, multiple budget windows and per-model budgets. https://docs.litellm.ai/docs/proxy/budgets and https://docs.litellm.ai/docs/proxy/key_budgets. Claude Code and the SDK can sit behind a gateway via `ANTHROPIC_BASE_URL` plus a gateway credential, but Anthropic does not endorse or audit third-party gateways and does not support routing Claude Code to non-Claude models through any. https://code.claude.com/docs/en/llm-gateway

### Transcript per run

- Sessions are JSONL under `~/.claude/projects/<encoded-cwd>/` (or under `CLAUDE_CONFIG_DIR`); every prompt, tool call, tool result and response is in it. `list_sessions()` and `get_session_messages()` read them. https://code.claude.com/docs/en/agent-sdk/sessions
- `SessionStore` is a Python Protocol (`append`, `load`, optional list/delete) that mirrors transcripts to your own backend; reference adapters for S3, Redis and Postgres plus a conformance suite ship in the SDK repo. The local file is written first; mirror failures are best-effort and emit `mirror_error`. https://code.claude.com/docs/en/agent-sdk/session-storage
- Cost per run and per model: `total_cost_usd` and `model_usage` on the result message (includes subagents; `usage` alone does not). https://code.claude.com/docs/en/agent-sdk/cost-tracking
- OpenTelemetry traces, metrics and logs export is inherited from environment variables. https://code.claude.com/docs/en/agent-sdk/hosting
- Suggested seam rule: Pooka stores its own run record (Agent, Team, task, status, cost, model usage, session ID, final text) and a pointer to the full transcript, so the runtime's transcript format never leaks into the core.

### Auth and terms

- The SDK overview says Anthropic does not allow third-party developers to offer claude.ai login or rate limits for their products, including agents built on the SDK, unless previously approved, and points to API-key auth instead. https://code.claude.com/docs/en/agent-sdk/overview
- The legal page: OAuth is meant for subscribers and "ordinary use of Claude Code and other native Anthropic applications"; developers building products on the Agent SDK should use API keys (Console or a cloud provider); developers may not route requests through plan credentials for their users, nor collect or store claude.ai credentials. Advertised plan limits assume ordinary, individual use of Claude Code and the Agent SDK. Anthropic may enforce without notice. https://code.claude.com/docs/en/legal-and-compliance
- The same page says nothing stops customers provisioning their own API keys for their own authorized users, nor an end user signing into the unmodified Claude Code binary with their own plan. https://code.claude.com/docs/en/legal-and-compliance
- Consumer Terms (effective 2025-10-08): no bots, scripts or other automated access except via an Anthropic API key or where Anthropic explicitly permits it; no sharing login or credentials with others; no reselling the Services. https://www.anthropic.com/legal/consumer-terms
- Anthropic itself documents `claude setup-token` (one-year `CLAUDE_CODE_OAUTH_TOKEN`) "for CI pipelines and scripts", and the SDK docs mention it for "if you run the agent yourself under your own Claude subscription". That is the explicit permission for one person's own self-run automation. The token cannot start Remote Control or fetch claude.ai connectors. https://code.claude.com/docs/en/authentication and https://code.claude.com/docs/en/agent-sdk/session-storage
- Plan usage: with plan login the SDK and `claude -p` draw from subscription limits shared with interactive use. A June 2026 change that would have split SDK use into a separate monthly credit is paused with no stated resume date. Separately, Max, Ultra and Team plans now include monthly API credits, usable only with an API key from the linked Console organization (note dated 2026-10-07). https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan
- Auth precedence: an `ANTHROPIC_API_KEY` in the environment is always used in `-p` mode when present, ahead of `CLAUDE_CODE_OAUTH_TOKEN`; a stray key silently flips billing. https://code.claude.com/docs/en/authentication
- Hosting later: any product Pooka operates for others must use API keys. If Pooka ever runs Claude Code itself in a hosted product, the legal page requires the Commercial Terms, an unmodified binary, and each end user authenticating with their own credentials rather than Pooka paying or reselling. The resale position for a Messages-API product on Commercial Terms: unverified. https://code.claude.com/docs/en/legal-and-compliance
- Branding if Pooka names its runtime: "Claude Code" naming is not allowed for SDK-built products; "Powered by Claude" style is. https://code.claude.com/docs/en/agent-sdk/overview

### Router options (for the harness adapter)

- LiteLLM: Python SDK plus a proxy giving a unified OpenAI-style interface over 100+ providers with spend tracking, logging, routing and per-key budgets. Best fit when per-Agent hard caps or non-Claude models matter. https://docs.litellm.ai/docs/proxy/budgets
- OpenRouter: one API over many models, with an Anthropic-style base URL (`https://openrouter.ai/api`) that Anthropic-format clients can use. Credit limits, fees and data-retention policy: unverified from the pages I could read. https://openrouter.ai/docs/quickstart
- Anthropic also hosts a managed option (Claude Managed Agents: hosted agent loop in an Anthropic sandbox). Not evaluated in depth; relevant to the hosted future, not v0. https://code.claude.com/docs/en/agent-sdk/overview

## Why the SDK for v0

1. It is the same engine as headless Claude Code (tool loop, compaction, permissions, MCP, subagents), so we inherit the maintained parts instead of rebuilding them, and the earlier approach of a headless CLI with `stream-json` in a container carries over.
2. Over bare `claude -p` it adds what Pooka's core needs: typed messages, in-process custom tools (Decision tool), permission and hook callbacks (the "spend, publish, message outside is always a Decision" line can be enforced in one place), session resume (park a run on a Decision, resume after the answer), a `SessionStore`, per-subagent model and tools.
3. It already expresses the tiered stack: a lead on `claude-fable-5-2` (or `claude-opus-5-5`), workers on `claude-sonnet-5-5` and `claude-haiku-5-5`.
4. Costs in the harness path are large: compaction, MCP client, permission gating, transcript and caps all become Pooka code, in a fast-moving beta surface.
5. The seam keeps the harness available. Its one real advantage (non-Claude models, router budgets, no subprocess) is not needed by v0.

## Seam sketch (shape only)

```
AgentSpec: name, model, system_prompt, tool_packs (MCP configs), limits(max_usd, max_turns, wall_clock_s), auth_mode
AgentRuntime.run(spec, task, session=None) -> AsyncIterator[RunEvent]; final RunResult
RunResult: status (ok | budget | turns | timeout | error), cost_usd, model_usage, session_ref, final_text, pending_decision?
```

Contract tests run against a fake runtime and the SDK adapter. The supervisor owns wall-clock timeout (SIGINT, then SIGTERM) and records cost even on error results.

## Open risks

1. Plan-auth terms and enforcement. Permitted for one person's own scripts per Anthropic's docs, but "ordinary individual usage" is undefined for always-on multi-Agent schedules, and the paused June change could return. Mitigation: API key default, subscription opt-in.
2. Two Persons on one subscription. Consumer Terms forbid sharing credentials. Whose credential Teams run under needs an owner decision (see map items on secrets and accounts).
3. Cap accuracy. Budget cap is a client-side estimate that can overshoot; there is no wall-clock cap. Add a workspace spend limit (API key) and a supervisor timeout.
4. Software-shaped defaults against a "core knows nothing about software" rule. A spike should confirm a locked-down Agent (`setting_sources=[]`, custom prompt, allowlist) behaves with no shell or file tools for a Books or Etsy style Team.
5. Non-Claude models need a second runtime; the seam must not leak SDK types.
6. Subprocess cost. About 1 GiB per live Agent; schedules should stagger and use ephemeral runs.
7. Version churn. The CLI is pinned to the SDK version and changes often; pin and read the changelog. Python SDK lacks some TypeScript options (`autoCompactWindow`, `omitClaudeMd`, `persistSession: false`), and resuming from a store with `apiKeyHelper` in user settings fails in Python. https://code.claude.com/docs/en/agent-sdk/subagents and https://code.claude.com/docs/en/agent-sdk/session-storage
8. MCP OAuth is the app's job, not the SDK's. Token refresh and per-Workspace storage belong in the Secrets design.
9. Anthropic-side beta features (compaction, MCP connector, tool runner) are betas; the harness adapter would inherit that churn.
10. Unverified items: Commercial Terms position on a Pooka-run hosted Messages-API product, OpenRouter fees and data policy, and exact CLI flag for turn limits (the SDK `max_turns` is confirmed; the CLI flag was not in the pages read).

## Decisions for the map owner

1. Default auth for v0: API key (recommended) vs own-subscription token. Recommend API key by default, subscription as opt-in for the single self-hosting Person; confirm whether the monthly API credits on the owner's plan make the API path cheap enough.
2. Whose credentials each Team runs under when two Persons share a host. Recommend one credential per Person, Teams run under the Person who owns them.
3. Claude-only in v0, with non-Claude models deferred behind the second adapter. Recommend yes.
4. How a Decision pauses a run: park-in-loop vs end-and-resume. Recommend end-and-resume (no idle subprocess), to be settled in the Decisions ticket.
