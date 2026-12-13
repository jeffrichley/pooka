# Research: tool packs, how abilities plug in

Ticket: jeffrichley/pooka#8 (map: #2). Researched 2026-12-13. Facts cite a URL; claims marked **(unverified)** or **(secondary)** could not be confirmed against a first-party page and need a recheck before anyone builds on them. Summaries are in our own words.

## 1. Answer in brief

- **A tool pack is a small directory the core can load: a manifest, one MCP server (the capability), and an optional skill folder (how to use it well).** MCP is the plug format; skills sit beside it as guidance, not as the capability boundary.
- **Grants are the core's job, not the pack's.** The core builds each Agent's session from only the packs granted to that Agent: it hands the Claude Agent SDK only those servers and names only the allowed tools.
- **Credentials belong to the Workspace, are injected by the core at server start, and never enter an Agent's context.** Least privilege comes from narrow tokens (OAuth scopes, fine-grained tokens, read-only server flags), not from trusting the Agent.
- **The hard line (spend, publish, message outside) is enforced by the core on tool metadata, not by pack authors.** Each tool in the manifest carries an effect class; calls with effect `public`, `spend` or `outbound` become Decisions.
- **v0 should ship packs for GitHub, Google (Gmail, Calendar), and a Pooka-written local "book interiors" pack plus image generation. Etsy is possible but carries an access-approval risk. KDP stays a Person's hand.**
- **KDP verdict: no public publishing API found; do not automate the KDP web UI in v0.** The Team produces the files and listing text; a Person uploads and presses publish. See section 6.

## 2. What a tool pack should be

### 2.1 MCP is the plug format

- MCP defines two standard transports: **stdio** (host launches the server as a subprocess) and **Streamable HTTP** (server is an independent HTTP endpoint). Clients are told to support stdio where possible. Source: https://modelcontextprotocol.io/specification/2025-06-18/basic/transports
- Streamable HTTP servers must validate the `Origin` header, should bind to localhost when local, and should authenticate. Same source.
- Authorization is optional. For HTTP it follows OAuth 2.1 (PKCE, resource indicators, protected-resource metadata discovery). For stdio the spec says do **not** use that flow and instead take credentials from the environment. Source: https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization
- The spec forbids token passthrough: an MCP server must only accept tokens issued for itself and must use a separate token to call upstream APIs. Same source. Consequence for Pooka: the Workspace token for Etsy, GitHub etc. is held by the pack's server, never forwarded between packs.
- The Agent SDK (Python and TypeScript) takes `mcpServers` per session in three shapes: stdio command, HTTP/SSE URL with headers, and in-process SDK servers (tools written as functions in our own code). Source: https://code.claude.com/docs/en/agent-sdk/mcp
- Pooka is Python, so a pack we write ourselves can be an in-process SDK MCP server or a stdio Python process, and third-party packs are mostly `npx`/Docker stdio or a remote HTTP URL. All look the same to the core.

### 2.2 Skills versus MCP

- A skill is a directory with `SKILL.md` (name, description, instructions) plus optional reference files and scripts. Only name and description sit in context until the skill triggers; the body and files load on demand. Source: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
- In Claude Code, skills run with the machine's network access and the agent's shell, so a skill is **not** a permission boundary; the docs also warn that a malicious skill can direct tool or code use. Same source.
- MCP tools are typed calls the host mediates and names (`mcp__<server>__<tool>`), so the host can allow or deny each one. Source: https://code.claude.com/docs/en/agent-sdk/mcp
- Recommendation: use MCP for anything with an effect or a credential. Use a skill folder inside the pack for instructions (when to use these tools, house style, checklists). A pack without MCP (pure instructions) is allowed but grants nothing.
- Subagent definitions can also preload named skills (`skills` field). Source: https://code.claude.com/docs/en/agent-sdk/subagents

### 2.3 Proposed pack shape (for the spec, not final)

```
packs/<name>/
  pack.toml        # manifest
  skill/SKILL.md   # optional guidance, loaded for Agents granted the pack
```

`pack.toml` declares:

- `name`, `version`, `summary`.
- `server`: how to run it: `stdio` (command, args), `http` (url), or `python` (importable module for in-process).
- `credentials`: named slots the Workspace must fill, each with kind (`api_key`, `oauth`), required scopes, and where it lands (`env VAR` for stdio, `header` for HTTP).
- `tools`: every tool name with an effect class: `read`, `write` (reversible, private to the Workspace), `public` (publishes), `spend`, `outbound` (messages a third party). Unclassified tools default to the most restrictive class.
- `presets`: named subsets, e.g. `readonly`, `triage`, so a grant can say "github:readonly".

Adding an ability = adding a directory. The core only reads manifests, so it never changes. The core cannot trust the manifest's effect classes for third-party servers blindly: classification is reviewed when a pack is installed, and a Person can tighten but not loosen it.

## 3. Grants and per-Agent restriction

How a host limits tools per client, in the Agent SDK:

- Tool names are `mcp__<server>__<tool>`; `allowedTools` accepts exact names and server wildcards (`mcp__github__*`). It **auto-approves**; it is not by itself a deny-list. Source: https://code.claude.com/docs/en/agent-sdk/mcp
- Subagents (`AgentDefinition`) have a `tools` list (restricts what they get), `disallowedTools` (accepts `mcp__server__*` patterns to strip a whole server) and `mcpServers` (adds servers by name or inline). Source: https://code.claude.com/docs/en/agent-sdk/subagents
- Concurrency, depth and spend caps (`max_budget_usd`) exist per query. Same source.

Recommended grant model:

1. A **grant** is `(Agent, pack, preset or explicit tool list)`, stored per Workspace.
2. For each Agent run, the core builds a fresh SDK session whose `mcpServers` contains **only** the granted packs and whose allowed tool list is the union of the granted presets. An Agent never sees the existence of ungranted packs.
3. Defence in depth: also pass `disallowedTools` for every `write/public/spend/outbound` tool the preset excludes, and route tools of effect `public`, `spend`, `outbound` through the core's Decision path. Whether the SDK's permission-prompt hook is the right interception point is a spike item (the MCP page documents a `permissionPromptToolName` option but this research did not test it).
4. Template-defined Agents carry grant requests; the Lead may propose a grant change but each change is a Decision (matches the map's rule that structural changes are Decisions).
5. Second layer for servers that support it: server-side narrowing. GitHub's server supports `--read-only`, `--toolsets` and exact `--tools` lists. Source: https://github.com/github/github-mcp-server

## 4. Credentials per Workspace

- **stdio servers:** the core spawns the process with `env` set from the Workspace's secrets (the SDK passes an `env` map per server; `.mcp.json` supports `${VAR}` expansion). The Agent's model context never contains the value. Source: https://code.claude.com/docs/en/agent-sdk/mcp
- **HTTP servers:** the core adds an `Authorization: Bearer` header. The SDK does **not** run an interactive OAuth flow; a needs-auth server is reported and its tools are absent. So the Pooka web app must run the OAuth flow (it already needs login for phone use) and store the token. Source: same SDK page.
- **Token refresh:** Pooka's core refreshes tokens. Etsy access tokens last one hour and refresh tokens 90 days, and a refresh cannot widen scope. Source: https://developers.etsy.com/documentation/essentials/authentication . Google servers need offline access requested to avoid hourly re-sign-in. Source: https://developers.google.com/workspace/guides/configure-mcp-servers
- **One server process per (Workspace, pack, credential set)**, never shared across Workspaces. If two Agents in a Team need different privilege on the same service (a reader and a writer), give them two credential sets or two presets backed by two tokens, not one broad token.
- **Least privilege by service:**
  - GitHub: fine-grained token per repo set (the SDK docs show a PAT in a header). Source: https://code.claude.com/docs/en/agent-sdk/mcp
  - Etsy: request only the scopes needed (`listings_r` and `listings_w` separate; `transactions_r`, `shops_r`...). Granted scope may be a subset of requested; changing scopes needs re-authorization. Source: https://developers.etsy.com/documentation/essentials/authentication
  - Google: separate readonly versus modify scopes (`gmail.readonly`, `gmail.compose`, `gmail.modify`; `calendar.events.readonly` versus `calendar.events`). Source: https://developers.google.com/workspace/guides/configure-mcp-servers
- **Where secrets live** (env file, OS keychain, sops, a secrets manager) is the map's open "Secrets" item and is left to that ticket. The pack interface only needs "core resolves slot X for Workspace W at spawn time", so any store fits behind it.
- **Playwright specifics:** browser sessions hold logins in a persistent profile directory per project, one browser per profile. Treat that profile as a credential and give it one directory per Workspace. Source: https://github.com/microsoft/playwright-mcp

## 5. Available packs per test Team

"Ship" = reasonable v0 candidate. "Write" = Pooka would build it.

### 5.1 Code (GitHub issues to reviewed PRs)

| Need | Option | Notes |
|---|---|---|
| GitHub issues, PRs, reviews | Official GitHub MCP server, remote (`https://api.githubcopilot.com/mcp/`) or local Docker/binary | OAuth or PAT; toolsets, exact tool list and `--read-only` available. Source: https://github.com/github/github-mcp-server |
| Local code, tests, sandbox | Not an MCP concern | Core map says Docker sandboxes live in the Code Template or a pack. **Write** a sandbox/exec pack (gap) |

Note: the reference GitHub server under the MCP org is archived; the maintained one is GitHub's own. Source: https://github.com/modelcontextprotocol/servers

### 5.2 Assistant (Gmail, Google Calendar)

| Need | Option | Notes |
|---|---|---|
| Gmail | Google's own remote MCP server `https://gmailmcp.googleapis.com/mcp/v1` | Streamable HTTP, OAuth 2.0, scopes readonly/compose/modify |
| Calendar | `https://calendarmcp.googleapis.com/mcp/v1` | Scopes freebusy, readonly, events |
| Drive (if needed) | `https://drivemcp.googleapis.com/mcp/v1` | `drive.readonly`, `drive.file` |

Source for all: https://developers.google.com/workspace/guides/configure-mcp-servers . The OAuth client must be flagged for an AI agent; the page lists a Claude redirect URI, so Pooka needs its own registered redirect to its web app. Whether the Gmail server exposes a send tool (versus draft only) was not verified: **(unverified)**. Sending mail is `outbound` under the hard line either way.

### 5.3 Etsy store

| Need | Option | Notes |
|---|---|---|
| Listings (create draft, update, images, files, inventory) | Etsy Open API v3 | Spec lists createDraftListing, updateListing, uploadListingImage, uploadListingFile, updateListingInventory, etc. Source: https://www.etsy.com/openapi/generated/oas/3.0.0.json |
| Orders, payments, reviews | Same spec: getShopReceipts, getPayments, getReviewsByShop, createReceiptShipment | Same source |
| Buyer messages | **No conversations or messages endpoint exists in the v3 OpenAPI spec** | Same source (checked every path). Messaging stays manual on Etsy |
| MCP server | None first-party found. **Write** a thin Etsy pack over the spec (spec is machine-readable, so generation is plausible) | Not searched exhaustively for third-party servers |
| Scopes | `listings_r/w/d`, `transactions_r/w`, `shops_r/w`, `profile_r/w`, `email_r`, `address_r/w` | https://developers.etsy.com/documentation/essentials/authentication |
| Rate limits | Per-app per-second (QPS) and per-day (QPD, sliding 24 h) limits, exposed in `x-limit-*` and `x-remaining-*` headers; 429 with `retry-after`. Exact numbers are shown in the developer portal, not the docs | https://developers.etsy.com/documentation/essentials/rate-limits |
| Access approval | Personal-access apps are said to be auto-approved; commercial access is hard to get **(secondary: developer discussion)** | https://github.com/etsy/open-api/discussions/1663 |
| AI/LLM apps | An Etsy representative stated in a developer discussion that applications relying on generative AI or LLM tools were not being allowed. Not seen on a first-party policy page; Etsy's API terms page returned 403 to our fetcher | https://github.com/etsy/open-api/discussions/1387 . Treat as a **go/no-go risk** to confirm with Etsy before building |
| Image upload workflow | Draft first, add images/files, then publish | Publish is `public`, always a Decision |

Etsy's seller policies on AI-made items and on bot-generated listings were only found in a news report (https://digitalcommerce360.com/2026/10/26/etsy-ai-policy , **secondary**). Confirm on Etsy's own policy pages.

### 5.4 Books (Amazon KDP written, coloring, word-find)

| Step | Option | Notes |
|---|---|---|
| Writing text | The model itself | No pack needed |
| Cover and interior images | OpenAI Image API (generations and edits) | https://developers.openai.com/api/docs/guides/image-generation . Other providers (Replicate, Stability, Gemini) not verified. **Write** a small image pack with a provider interface (spend class `spend` if billed per call) |
| PDF building | Python libraries: fpdf2 2.9.0 (LGPL-3.0, Pillow-based, SVG import, TrueType subsets), ReportLab 5.1.3 (BSD, open-source core), WeasyPrint 70, pypdf 7.3.1 (BSD) / pikepdf 10.18 (MPL-2.0) for merge and fix-ups | Versions and licences from PyPI JSON; fpdf2 features: https://py-pdf.github.io/fpdf2/ ; ReportLab: https://docs.reportlab.com/reportlab/userguide/ch1_intro/ |
| Word-find generation | **No maintained library confirmed** (a PyPI lookup for `wordsearch` returned nothing usable) | **Write** a small generator (grid placement, answer key, difficulty); it is a short, testable algorithm |
| Coloring pages | Image generation for line art, then OpenCV (Apache 2.0) or Pillow clean-up (threshold, dilate, size to trim) | Packages: https://pypi.org/project/opencv-python-headless/ , https://pypi.org/project/pillow/ . Quality gate is a Person Decision |
| Trim size, bleed, margins, low-content rules | KDP help pages | Low-content topic exists in the KDP help tree but the page text was not retrievable; **(unverified)** |
| Publish to KDP | See section 6 | Not automated in v0 |

Book interiors, word-find and coloring clean-up all run locally with no credentials, so one Pooka-written pack ("book-interiors") with a Python in-process MCP server covers them.

## 6. Amazon KDP: API, terms, browser automation

**Verdict: no public publishing API confirmed; scripting the web UI is a terms and account-loss risk we should not take in v0.**

Facts:

- KDP help describes upload only as a manual action from the Bookshelf (upload manuscript, preview). The search of KDP help topics found no API or bulk-upload channel. Sources: https://kdp.amazon.com/en_US/help/topic/G200641240 and search results at https://kdp.amazon.com/help/topic/G200641240 . Absence of an API is **inferred** from no documentation, plus a secondary blog (https://theopsdesk.pages.dev/blog/kdp-publishing-automation-manuscript-to-listing.html) that says the same and describes Playwright-style form prefill as fragile.
- The KDP Terms and Conditions text we could read has no clause that names bots, scripts or APIs. The closest provisions: one person per account and no letting a third party use the Program through your account (4.3); no manipulating, abusing or exploiting the service (5.8(f)); royalty withholding for deceptive or fraudulent activity (5.4.8). It incorporates the Program Policies, Content Guidelines and the Amazon.com Conditions of Use by reference. Source: https://kdp.amazon.com/terms-and-conditions (redirects to the agreement text).
- We **could not retrieve the Amazon.com Conditions of Use** (the help URLs returned "Page Not Found"). A compliance-summary site claims they bar robots and automatic access (**secondary**: https://conductatlas.com/platform/amazon/amazon-conditions-of-use/user-conduct-and-prohibited-activities/ ). Read the real text before any decision to automate. Until then assume automated access to Amazon properties is disallowed.
- Content rules apply regardless of automation: authors must tell KDP about AI-generated text, images or translations at publish time; AI-assisted editing does not need disclosure. Source: https://kdp.amazon.com/en_US/help/topic/G200672390
- Browser-automation tool exists: Playwright MCP (Microsoft) drives a real browser via the accessibility tree, supports persistent profiles, an extension mode that attaches to a running logged-in Chrome, and origin allow/blocklists that the docs say are not a security boundary. Source: https://github.com/microsoft/playwright-mcp

Recommendation:

- Books Team does everything up to a **ready-to-upload package** (interior PDF, cover PDF/image, title, subtitle, description, keywords, categories, AI-disclosure answers) and delivers it as a Decision ("ready to upload"). A Person uploads and publishes. This also satisfies the hard line (publishing is always a Decision).
- Do not ship a KDP Playwright pack in v0. If Jeff later wants one, make it a separate ticket after reading the Conditions of Use and Program Policies, with read-only status checks first, and keep it in the human-in-the-loop lane (never auto-publish).

## 7. Gaps Pooka must write

| Gap | Why |
|---|---|
| Pack loader, manifest schema, effect-class enforcement | Core: reads `pack.toml`, builds per-Agent sessions, routes `public/spend/outbound` to Decisions |
| Workspace credential resolver and OAuth flows in the web app | The SDK will not run interactive OAuth; Google and Etsy need it |
| Etsy pack | No first-party MCP server found; the OpenAPI spec is available |
| Book-interiors pack (PDF, word-find, coloring clean-up) | No complete library found; word-find needs writing |
| Image generation pack | Provider interface and cost metering; only OpenAI verified here |
| Code sandbox/exec pack | Needed by the Code Team; outside MCP reference servers |
| Pack install-time review tooling | Classify third-party tools' effects; pin versions (the SDK docs and skill docs both warn that untrusted tools and skills can misuse access) |
| Per-pack tool-call logging | Feeds the map's Observability item |

## 8. v0 packs recommendation

Ship: **GitHub** (Code), **Google Gmail and Calendar** (Assistant, drafts and reads first), **book-interiors** and **image generation** (Books), and the **sandbox** pack. **Etsy** only if Etsy confirms access for an LLM-driven app; otherwise the Books Team is the v0 second Team (map says Code plus Books or Etsy). KDP: no pack.

## 9. Risks

1. **KDP terms**: automation of the KDP site may breach the Conditions of Use and risk the account and royalties; the terms we read forbid account sharing and misuse and incorporate documents we could not read. Mitigation: human upload.
2. **Etsy access**: reported refusal of AI/LLM-driven apps and hard-to-get commercial access; app approval can be revoked. Personal-use scope may cover a single shop, but this is **(secondary)**.
3. **Etsy messaging**: not exposed by the API, so a Team cannot read or reply to buyer messages through it.
4. **Platform AI rules**: KDP requires AI disclosure; Etsy has AI listing policies **(secondary)**. A Team must record how each item was made.
5. **Skills are not a security boundary** (full shell and network in Claude Code), so only MCP-mediated tools should carry credentialed effects; third-party skills need auditing.
6. **MCP server trust**: community servers execute with the credentials we hand them, and `allowedTools` auto-approves rather than denies. Pin versions, pass only the needed env, and use server-side read-only flags where they exist.
7. **Hosted Google endpoints are new**: product names and scope lists may change; wrap them behind the pack interface.
8. **Playwright MCP** is not a security boundary and includes an arbitrary-code tool; if ever used, run it sandboxed per Workspace.
9. **Spec drift**: MCP authorization changed across spec versions (2025-03-26, 2025-06-18); the pack interface should hide transport and auth details from Agents.

## 10. Not verified in this pass

- Amazon.com Conditions of Use text, KDP Program Policies, KDP low-content page text.
- Etsy first-party API terms and seller AI policy (403 on our fetch).
- Exact Etsy rate limit numbers (shown only in the portal).
- Image providers other than OpenAI; word-find libraries beyond a quick PyPI lookup.
- The Agent SDK's exact permission-callback hook for enforcing the hard line.
- Whether Google's Gmail MCP exposes a send tool.
