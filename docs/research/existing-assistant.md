# Existing assistant onto Pooka

Research for [#12](https://github.com/jeffrichley/pooka/issues/12): how does an existing executive-assistant agent map onto Pooka? Written 2026-12-13. Read-only look at the assistant's live setup (its vault and config on the owner's other machine) and at the code of its in-progress rewrite. Nothing was changed. Content is summarised, never pasted; names, addresses, schedules' contents and credentials are left out on purpose (this repo is public).

## Sources

- The live vault and config: top-level instructions file, hook/pipeline config, MCP config, hooks, skills, the vault's operations and heartbeat files, the playbook index (whose schedule table was built from the scheduler's own store), and the management-mandate file.
- The rewrite's repo: `CLAUDE.md`, `GLOSSARY.md`, ADRs 0001, 0005, 0006, 0007, 0008, and the module list under `src/`.
- The assistant's own account: answers it gave about how it works (triggers, tools, how it reaches the owner, what needs approval, memory, live state outside the vault, its pain points). Treated as a primary source beside the vault and the repo; where they disagree it is called out below.
- Not read: the scheduler's live store, the message bus's store, the credential vault, any personal, family or private-register content. Those are in the open questions.

## Two things hide behind "the assistant"

1. **Live assistant.** Claude Code sessions on a Windows box, wrapped by a home-grown "agent core" daemon (message bus, one scheduler, Discord adapter, notify MCP). Memory is a Markdown vault of about 1,900 files. Roughly 55 scheduled jobs across it and one peer agent are held in the daemon's scheduler store.
2. **Its rewrite.** A Python daemon, CLI and PWA that replace the agent core: one install per principal, a workforce of agents each with a home and a store, a task ledger, routines with cheap checks, a vault the agents never read, push to a phone. Not confirmed to be live yet.

They disagree in places (see "Where code and live setup disagree"). This note maps the **live behaviour** onto Pooka, and uses the rewrite as evidence of where the owner already wanted the design to go.

## What it does today

**Role.** One agent that is the owner's "chief of staff": it manages the owner's calendar, mail triage, commitments, projects, personal logs, daily rhythm and reporting. It also acts as a lead of sorts: it assigns and chases work for a second peer agent and spawns short-lived helpers ("minions") for mechanical jobs. It is a single long-lived session that is woken by messages and scheduled fires; it keeps its own identity files and loads them through hooks at session start.

**Capabilities (grouped).**
- Calendar: pull events across about six calendars (owner's, shared family, a template week, work feeds, spouse's), classify each row, alert before events.
- Mail: hourly unread sweep, triage by playbook, a small whitelist of classes it may trash silently, everything else left alone. It also has its own mailbox (a separate hosted inbox) for correspondence of its own.
- Briefings: morning brief, evening brief, weekly digest, as structured Discord embeds built by a brief framework (playbook + gather config + size caps).
- Tracking: a "shelf" of one file per tracked item (importance, waiting-on, due, surface-on), a status board, a task tool; a people registry; a project portfolio view.
- Reflection and upkeep: nightly day summary, weekly reflection and retro, vault lint, backups with an independent verification job, credential health probe, service liveness probe, "toil" finder that files tickets for repeated manual work.
- Domain jobs: daily and weekly personal check-ins and reviews, weekly work report, monthly reports (it drafts, the owner submits), screening availability slots, travel checklist, research briefs, software-factory status cadence for a side project.
- Personal-life features specific to the owner, including presence detection from a desk camera and a private register that exists and must stay terminal-only (see "Surfaces"). Described only as categories; none maps onto Pooka v0.
- Housekeeping tools: queue depth, silence clock, heartbeat log writer and validator, alert gate, GitHub sweep scripts, a dashboard server.

**Schedules (kinds, not contents).** Read from the scheduler's own table via the playbook index:
- hourly per the vault, every 30 minutes per the assistant's own account: heartbeat (calendar, mail, queue, alert, log row)
- every ~4 h: liveness probe
- daily: ~15 jobs, overnight upkeep (reflection, credential probe, backup, backup check), morning and evening briefs, a personal check-in, a thinking session, a "want to say" check, an end-of-workday check-in, a proof-of-life ping to the peer, a batched "what we need from you" message
- weekly: digest, sprint-style cadences, vault lint (twice), weekly report, personal reviews, drift check, reflection
- monthly and quarterly: report drafting, a quarterly notice
- also fires on a **condition**: a mail arrives, an idea is thrown out, the owner is scattered, a "desire" envelope arrives, output is about to ship.

**Triggers.** Cron-like jobs from the scheduler (each fire is a message in the agent's inbox that must be acknowledged, or it is redelivered up to five times); direct messages from the owner on Discord or in the terminal; messages from the peer agent; conditions the playbooks name. The ack rule is a recurring source of failures: eleven playbooks did not mention it.

**Tools and abilities (kinds).**
- Google Workspace through a CLI (Gmail, Calendar, Drive, Docs, Sheets, Slides, Contacts, Tasks).
- A hosted mailbox API for the assistant's own address.
- Discord via bus envelopes (send, edit, react, history, threads, polls, events).
- A desktop notification (toast) MCP server.
- The bus MCP (send, consume, handle/ack, peek, reply, compose and submit briefs, show my day, scheduler tool calls).
- GitHub CLI and git (backups, repo sweeps, issue tickets).
- Local scripts in Python, shell, search over the vault (semantic search), PDF and render tooling, TV and device control, a desk-camera presence sensor.
- Full Bash, Read, Edit, Write are allowed (no permission gating).

**Credentials (names and kinds only).** An encrypted local vault per agent, accessed through a small CLI; an OS keyring holds the key. Kinds held: OAuth tokens for the Google account, a chat-bot token, a source-host access token, an API key for the hosted mailbox, a few other third-party API keys and device keys, and several service logins. A credential-health probe runs nightly. Values were not read. (The rewrite replaces this: the daemon holds the vault, agents never see values.)

**What it asks its owner.** Mostly in Discord, mixed into briefs and check-ins:
- "Block check - in it?" when a calendar block is running and the owner is active elsewhere (a question, never a verdict).
- Unclassified shared-calendar rows (one short question).
- Whether a mail class may be trashed (answered per class, not generalised).
- Daily sync: five end-of-day questions.
- Batched questions from itself and its peer, once a day.
- Three-layer mandate: (1) decides alone, (2) decides, tells, acts if silent for 4 hours, (3) always the owner's: anything sent to another human, money, deletion, medical, family. A "stand down" word stops a thread; the mandate expires and reverts to ask-first if not re-confirmed.
- Project drift: "three surfacings, then decide or park it, and say which".

**How it reaches the owner.** Discord channels per topic (a briefings channel, one per project, one that is the assistant's own), desktop toast for time-critical alerts, the terminal session, and a phone-reachable dashboard or PWA that is under construction. Alerting rule: an event in the next two hours is alerted on every hourly fire until it starts (the owner asked for more nudging, not less).

**Memory layout.**
- Identity layer: soul, identity, user profile, preferences, curated long-term memory index, operations schema. Injected by session-start hooks; some marked fatal if missing.
- Vault proper (Markdown, hyphen-case): projects by category, people registry, a status board plus one file per tracked item, playbooks, daily summaries (nested by month), reference, ideas, dreams, and a folder of the assistant's own reflections.
- The bus's store is the record of what happened; the nightly job writes the human-readable day summary from it. Older raw logs are archived and no longer written.
- Rules: promote only what is recurring, stable or a decision; one home per fact; pointers rather than copies; a lint job checks staleness, orphans and contradictions.
- Handoff files across sessions were retired; one very long session is used instead.

## Mapping onto Pooka's terms

| Live assistant | Pooka term | Fit |
|---|---|---|
| The owner | **Person** | Clean. One owner, one Workspace. |
| The whole install | **Workspace** | Clean. |
| The assistant plus its helper agent(s) | **Team** ("Assistant" Team) | Clean. |
| The assistant talking to the owner, assigning work, chasing the peer | **Lead** | Mismatch: today it also does most of the work itself. In Pooka the Lead does none. |
| Single long-running session doing everything | split into **Agents** | Needs a deliberate split (below). |
| Peer agent, minions | **Agents** | Peer's work fits. Minions (throwaway helpers within one session) are runtime detail, not Pooka Agents. |
| Task shelf (one file per item with waiting-on, due, surface-on) | **Queue** (owner's commitments) | Fits, but the shelf is also an input to alerting. Owner-facing "waiting on owner" items are really Decisions. |
| People registry, preferences, house style, project READMEs, daily summaries, reference | **Records** | Fits: information Items with no status. Free-form Markdown vault is much richer than a Record Item. |
| Hourly/daily/weekly jobs | **Schedules** on Agents | Fits time triggers. Condition and signal triggers do not (below). |
| One fire + ack | **Run** | Fits; Pooka's Run has transcript and cost, which the live setup lacks. |
| Playbooks (Markdown procedures per job) | Agent instructions in a **Template** (data) | Fits as data. Many are long and hold gotchas. |
| Skills (mail, calendar CLI, Discord, scripts) | **Tool packs** | Yes, with rewrite (below). |
| Briefs (embeds with size caps) | A Run's output sent via a messaging tool pack | Fits as a pack tool; formatting is channel detail. |
| "Block check", unclassified-row questions, project surfacing | **Decision** (a fact only the Person has, or a choice) | Fits, but the live assistant's "ask a question" is informal chat. |
| Mandate layers 1-3 | **Hard line** + Lead autonomy | Partial. See below. |
| Standing mail-trash whitelist | per-class permission | Not in Pooka v0 (hard line is global, not per-class). |
| Mail send, message anyone, money, deletes | **Hard line** (outbound, spend; delete is not in Pooka's line) | Outbound and spend fit. Delete does not. |

**Mandate versus Hard line.** Pooka's line is spend, publish, message-outside, always a Decision. The mandate's Layer 3 matches "message outside" and "spend". It adds deleting the owner's data, medical verdicts and anything about family, which Pooka's core does not know (ADR 0001) and which belong in a Template or pack. Layers 1 and 2 (act alone; act after a 4-hour silence) are exactly what Pooka v0 rules out: out-of-loop action past the hard line is explicitly out of scope ([#4](https://github.com/jeffrichley/pooka/issues/4)). The 4-hour silence-is-go rule is not a hard-line crossing (it is for reversible actions inside the Team), so it is a Lead behaviour. It still needs a Decision with a timer, which Pooka lacks.

## What moves over as-is

Data a Template can carry with no new code:
- The Lead's and Agents' instructions from the identity and playbook files (rewritten, since several are very long and carry incident history).
- Records seeded from the people registry, preferences, and operating conventions (as Markdown Items).
- The schedule table's time-based jobs: morning, evening and weekly briefs, daily check-ins, weekly reviews, monthly report drafting. Time of day, days, timezone.
- The mandate's content as Lead instructions: what to decide, what to tell, what to ask.
- The ask styles: question without a verdict, three surfacings then decide-or-park, batch questions once a day.
- Hygiene rules: promote only the durable, one home per fact, lint for stale and orphaned records.

## What becomes a tool pack

- **Google pack** (Gmail, Calendar, Drive, Docs, Sheets): Google's own remote MCP servers are the candidate named in the tool-packs note. The live setup uses a CLI instead; the rewrite deliberately avoided vendor MCP servers because their OAuth cannot run headless and raw text reaches the model unmarked. Pooka's call (#8) already chose MCP packs and says the web app runs OAuth; the "untrusted text" marking the rewrite does is the part to carry over.
- **Own-mailbox pack** (hosted inbox API): send is outbound; read is read.
- **Messaging pack for the owner** (Discord today): it is the owner-facing channel, so it is not an "outbound" tool. It needs an owner-channel concept, below.
- **Notification pack** (toast, later push): read-only effect, owner-only.
- **Vault and tracking pack**: the shelf, status board and people registry as a List backing; likely just Pooka Lists, not a pack.
- **GitHub pack** (already needed for the Code Team): backups, repo sweeps, tickets.
- **Local scripts** (queue depth, silence clock, alert gate, log writer): small deterministic checks. Candidates for a "command job" or a pack tool.
- **Domain extras** (personal logging, work report render, PDF, device control): each its own optional pack, or left out of v0.
- **Desk camera presence**: a pack, owner-specific, not for v0.

## What Pooka is missing to host it

1. **Triggers other than a clock.** The assistant fires on a new mail, a calendar change, a task going overdue, and on "quiet for too long", and it uses cheap checks that run before waking a model so that an hourly job costs nothing when idle. Pooka's Schedule is "when an Agent wakes". Needed: signals and checks (or a pack tool an Agent can be woken by), and a no-model command job.
2. **A Decision that can be quiet or timed.** Mandate Layer 2 acts after 4 hours of silence, and the alerting rule fires an alert on every run until an event starts. Pooka's Decision waits for the Person and has no default-after-timeout or reminder cadence.
3. **A real owner channel, with threads.** The owner talks to the assistant through Discord topic channels, the terminal and soon a PWA. Pooka's "Lead is the only Agent the Person talks to" fits, but one Team per topic channel, standing threads, and inbound messages that start a Run are not in the model. Ack and redelivery rules (an unacked fire is redelivered, five tries) are an implementation detail the core must own.
4. **Always-on versus woken.** The live assistant is one session that stays alive for days, keeps working memory, and is addressed live. Pooka Runs are one wake each. Chat with the Lead needs either a long-lived Lead session or cheap resume from Records, and Pooka's runtime ticket (#7) leaves "how a Decision pauses a run" open.
5. **Reminders and one-shots.** "Do this on Tuesday" and "remind me at 4" are common. Pooka has Schedules per Agent, but not one-off fires or reminders that need no Agent.
6. **Per-class permission, beyond the single hard line.** A mail-trash whitelist per class, per-agent access to a credential, "alert every run" suppress rules. The core has one rule for all Teams.
7. **A Record that is a file tree, with search.** The vault is 1,900 linked Markdown files with typed frontmatter, wikilinks, semantic search and lint. A Pooka Record Item is a single entry. Either a Records backing by an external system (a directory of files) must be a first-class option, or the assistant's memory does not fit.
8. **Team memory beyond Records.** The assistant's value is mostly its accumulated notes, lessons and calibration (what the owner meant, what failed last time). This is the open "Team memory beyond Records" item on the map.
9. **The hard line is too short.** The assistant's own approval list adds deletion, form submission (with a standing exception), account or key creation, a firewall around employer work, and medical and family matters. Pooka needs either more effect classes (destructive; account or key creation) or a Template-level way to declare extra "always a Decision" tools, plus Decisions whose yes does not generalise to a class.
10. **Observability the assistant already relies on.** Per-fire telemetry rows, a log of each alert and its source, proof-of-life and liveness probes of the platform itself, and a check that confirms the post-condition ("the thing happened") not just execution. Pooka lists observability as open.
11. **Secrets for per-Person OAuth.** Tokens with read and act scopes split, granted per Agent, never seen by the Agent. Pooka's Secrets item is open; the rewrite's design (daemon-held vault, read and act secrets, grants) is a ready answer.
12. **Peer or sibling agents that talk.** The assistant chases a peer agent and sends it questions. Pooka's ADR 0001 says Agents never hand work to each other; that is consistent if the peer becomes an Agent of the same Team, but the live peer is a different assistant on a different machine and would be a second Team or Workspace. v0 has no Team-to-Team messaging.
14. **Job definitions as diffable files and postcondition checks.** The assistant's top two pains: schedules stored as blobs, and nothing verifying that a job did what it reported. Pooka's Run needs a postcondition and the Schedule needs a file source.
15. **Core-owned ack and delivery truth.** An Agent must not have to ack its own fire; a send must report delivered, not published.
16. **Queue health:** depth, age, a dead state and a triage path; liveness of every Agent against its Schedule.
17. **A terminal-only or private Decision mode.** A private register must never move to a networked surface.
13. **Presence and context signals** (desk camera, active in last 30 minutes, block running). Owner-specific; not a core gap, but a pack for owner context could be needed.

## Where code and live setup disagree

- **Scope.** The rewrite is a different system from what is live: a daemon-owned ledger, routines, push, a vault the agent never sees, provider-neutral verbs, no permission gating. Live is Claude Code, a bus, a scheduler and a keepass file the agent reads through a CLI.
- **Vocabulary.** The rewrite's glossary uses Workforce, Agent, Thread, Holder, Ledger, Routine, Signal, Check, Store, Record (a typed dated entry). Live uses "being", shelf, playbook, heartbeat, brief. The word **Record** means something different in the rewrite (an entry) than in Pooka (a List of information). The word **Item** too (a thread entry).
- **Triggers.** The rewrite has signals and checks (ADR 0007) and a ban on tasks that wait on the ledger. Live uses a pickled scheduler store, and acks as a mechanism the agent must remember.
- **Secrets.** Live: an encrypted local vault the agent reads through a CLI. Rewrite: agents never hold secrets (ADR 0005).
- **Integrations.** Live: a Google Workspace CLI. Rewrite: provider verbs run by the daemon (ADR 0006). Pooka #8: MCP packs.
- **Permissions.** Live: all of Bash, Read, Edit, Write allowed. The rewrite: runs "full out" too (ADR 0008), with a log and later gating. Pooka: hard line always a Decision.
- **Handoff.** Live retired handoff files; the rewrite has chat sessions per thread and warm spares.
- **Documented state.** Several live files say they were wrong for months about a path or a job, found later by measuring. Treat any one live document as possibly stale; the playbook index was rebuilt from the scheduler's store for that reason and says so.

## The assistant's own account (primary source), folded in

The assistant answered questions about itself. Summarised here; where it differs from the vault or repo, that is stated.

**Triggers.** All recurring work is envelopes from one scheduler (APScheduler v4 over SQLite), delivered to its inbox by a channel MCP server as a wake. No cron, no launchd, no webhooks. Every fire must end in an explicit ack, or it is redelivered, and the bus gives up at five. It counts 38 schedules aimed at it (of 56 total; 31 active, 7 paused). Cadences it names: a 30-minute heartbeat (calendar pull, mail sweep, queue depth, peer liveness, a told-but-unfiled check, the alert decision, a telemetry row, the ack); daily jobs (briefs, an evening sync, an early toil sweep, a personal check-in, a repo-activity gate, a thinking session, a want-to-say prompt, backup and backup-verified, an auth probe, a 3 a.m. reflection that writes the day record); weekly (review with a rubric, digest, retro, reflection, horizon check, a weekly check, sprint planning, work-activity roll-up, timesheet); monthly and quarterly reports, an unpark check, a quarterly review. Four jobs for one business project share one playbook so a paused-project guard lives in one place. Rule: a job prompt is a pointer to a playbook file and carries no steps. Prompts live as pickled blobs in the scheduler DB, which can be neither grepped nor diffed; when prompts carried checklists they drifted and two capabilities silently stopped for months. It wants task definitions as plain files in a repo.

**Tools.** MCP servers: the bus (send, reply, peek, consume, ack, list endpoints, day-record query, brief composition), the channel server (wakes), desktop notification, docs lookup, browser automation (acts in the owner's real browser), artifact publishing and hosted docs, and an HPC server that currently fails to connect. CLIs: Google Workspace, GitHub, its own chat-platform wrapper that builds envelopes, a vault-frontmatter tool, semantic vault search, and an email client on a dedicated agent address. Its own committed scripts are first-class tools: a telemetry appender with an executable schema, a queue-depth reader, an alert gate that reads its task shelf, a task-shelf writer (sole writer of that directory), a log writer (sole writer), a told-but-unfiled checker, a silence clock, a stale-pointer checker, a log validator. Credentials sit in a per-agent encrypted local vault and never cross the bus in plaintext.

**Surfaces to the owner.** (1) A chat platform with purpose-scoped channels: most output. (2) Desktop toasts for the time-critical; the owner twice asked for more notification, not less. (3) The terminal: where the owner answers most substantively, and the only permitted surface for the private register. (4) A shared-room screen, which is explicitly public. The owner answers irregularly; silence is not a signal; do not resend. A private register exists and must stay terminal-only; migration must not move it to a networked surface.

**Needs approval before acting (its list).** Sending any email or message on the owner's behalf (it drafts, the owner sends); anything financial; any deletion (always the owner's, no default); medical verdicts and thresholds (it reports readings and never grades them); submitting any form (one standing exception); family matters; creating any account, API app or key; anything touching the owner's employer work, which is firewalled from every third-party service. General rules: a granted batch is not a granted class; approval does not carry across contexts.

**Memory, in three layers.** Auto-loaded context (root instruction file, per-directory rule files loaded on touch, per-turn state injection, a curated memory index). A Markdown vault (identity, owner profile, operations map, one playbook per job, a tracking board plus one file per tracked item, per-project directories, daily summaries, diary, reference notes, feedback lessons written as trigger, tell and fix). Data files (telemetry TSV, a log in JSONL, task frontmatter, a quarterly-goals TSV), where the data file wins over a document. Lessons: a guard you must look up fires only once you already suspect; mechanisms that need feeding die; survivors execute, make the wrong state unrepresentable, or sit next to output already read. Truncating an always-loaded index eats its tail (it once held a consent rule), so head order matters.

**Live state that is not in the vault.** The scheduler store (the biggest); the bus store (the authority for what was actually sent); the daemon config and its conf.d jobs directory; the encrypted credential vault; presence-sensor state injected each turn; harness config (permissions, hooks that enforce real rules, skills, agent definitions), some of it in dotfiles; git remotes and identity; working repos on other drives; session transcripts (nothing reads them for state). A migration that copies only the vault loses most of this.

**Its pain points, ranked.**
1. Job definitions are not files.
2. Nothing verifies a job did what it reported. The scheduler's last-fire records a slot, not a dispatch, and reads green through an outage. It wants postcondition assertions.
3. Acks depend on a side effect, so they are missed when the output is a conversation or a decision not to act.
4. Delivery is not readable from the agent side: "published" is not "delivered".
5. Message length caps are found at send time and the practical ceiling is below the documented one. Enforce at compose.
6. Dead letters (373) and a queue at 219, with no triage path.
7. A peer agent was silent for 1,586 hours and nothing escalated. Liveness should be a property of the system.
8. Checks pass one layer above the failure. It wants a discriminator: "if this broke now, would the check still pass?"
9. Underscored job names against hyphenated file names broke three pointers for months.

**Where its account and the vault or repo disagree.**
- Heartbeat cadence: hourly (vault index and heartbeat file, fires at :50) against every 30 minutes (its account). One is stale; the scheduler store would say which.
- Schedule counts: the vault's scheduler skill says about 55 schedules in total; the assistant says 56 total, 38 targeting it, 31 active, 7 paused. Close, but the vault index also notes that jobs once listed as running were paused for days, so "active" is a claim that needs the store.
- The assistant calls its job prompts pointers with no steps. The vault agrees as a rule, but its own notes record job prompts that still inlined stale copies for months, and a defect class (an event job with empty data delivers nothing). So the rule is aspirational in places.
- The vault says a 3 a.m. reflection writes the day summary. The assistant adds a 5 a.m. toil sweep and a repo-activity gate not in the index table. Possibly newer, possibly paused.
- Handoff: the vault retires handoff files; the assistant's list of memory layers does not include them. Consistent.
- Approvals: the vault's mandate lists money, anything to another human, deletion, medical, family. The assistant's list adds forms, account and key creation, and the employer firewall. The mandate file and the assistant's behaviour have drifted apart, or the assistant has more constraints than it wrote down. Ask the owner.
- Rewrite repo: says agents never see secrets; the assistant says credentials never cross the bus in plaintext but it still calls a CLI to fetch them. Different guarantee.

**Approvals mapped to Pooka's hard line and effect classes.** Pooka's hard line is three items. The assistant's list is longer.

| Assistant needs approval for | Pooka today | Gap |
|---|---|---|
| Send any email or message for the owner | outbound effect, hard line | Fits. Drafts-then-owner-sends fits as a "compose" tool (write) with a send tool (outbound). |
| Anything financial | spend, hard line | Fits. |
| Any deletion, no default | none | **Gap.** No destructive effect class. |
| Medical verdicts or thresholds | none | **Gap.** Domain rule; a Template instruction at most, because the core does not know medicine. |
| Submitting any form (one standing exception) | publish if public; otherwise none | **Gap, and a standing exception shows per-class permission is needed.** |
| Creating any account, API app or key | none | **Gap.** A "grants itself new ability" class; also touches Secrets. |
| Anything touching employer work | none | **Gap.** A scope firewall: some data must never reach some packs. |
| Family matters | none | **Gap.** Domain rule. |
| "A granted batch is not a granted class" | none | **Gap.** Decisions carry no scope; a yes must not generalise. |

Question for the owner and for the map: should the core grow a fourth and fifth effect class (destructive; account or key creation), or should these stay Template-declared "always a Decision" tools? The first is simpler to enforce; the second keeps ADR 0001 honest.

**Pains mapped to what Pooka's Schedule, Run and Queue must guarantee.**
- Pain 1 (definitions as files): Template data is plain data in a repo, and Schedules must be created from it, not edited in a store. Fits Pooka's ADR; make it an explicit guarantee that a Schedule's source is a diffable file.
- Pain 2 (nothing verifies a job did what it reported): a Run needs a postcondition, not just an exit: the Item reached the state it should, the message was delivered. A Queue Item that stays open or has no linked result should fail the Run in the Lead's view.
- Pain 3 (acks missed): the core must ack a Run itself when the Agent ends, whatever the Agent did, so "a decision not to act" is a valid completion. Never make the Agent perform the ack.
- Pain 4 (published is not delivered): a send tool must return delivered or failed; the Run records the real result.
- Pain 5 (length caps): the messaging pack validates at compose.
- Pain 6 (dead letters, queue at 219, no triage): every Queue needs a visible depth, an age, a dead state with an owner, and a triage path through the Lead and a Decision.
- Pain 7 (silent peer): liveness is a property of the core: an Agent that has not had a Run complete within its Schedule's window is raised to the Lead, who raises a Decision.
- Pain 8 (checks one layer too high): observability ticket should require a falsifier per check.
- Pain 9 (names): the core uses stable ids and Templates use the same names for jobs and files.

**Three surfaces to a Decision inbox.** Chat channels, toasts and the terminal map onto one Decision inbox with push to the phone. Pooka's Decision "reached off-terminal and answered without a terminal" covers surfaces 1 and 2 and is the opposite of the assistant's own sensitive surface (3). Therefore: the Decision inbox must be able to mark a Decision as terminal-only or "do not render on a networked surface" for anything private. The shared-room screen implies a "do not show contents" mode. Silence is not a signal: no auto-resend, and the Lead decides when to re-ask (three surfacings, then decide or park).

**Memory layers mapped.** Auto-loaded context is Lead and Agent instructions plus a small per-turn state injection (a Template concern plus a core hook). The vault is Records (people, preferences, projects, daily summaries) plus Queue Items (tracking items) plus the fog (diary, feedback lessons, calibration). The data files are typed Records where "data wins over a document" suggests Records should be structured Items, not prose. The "fog" is exactly the open Team-memory item: the assistant's feedback lessons, with trigger, tell and fix, are the most valuable and least portable part.

## Suggested Pooka shape (for discussion, not a decision)

An **Assistant Team** with a Lead, and Agents by cadence rather than by topic, each with one Queue:
- Briefing Agent (morning, evening, weekly digest) over a Briefs Queue.
- Calendar and Mail Agent (hourly sweep, alerts) over a Sweep Queue.
- Upkeep Agent (reflection, lint, backup, probes) over an Upkeep Queue.
- Planning and review Agent (weekly planning, drift check, monthly reports) over a Plans Queue.
Records: People, Preferences, Projects, Commitments (or the shelf as a Queue plus a Records view), Daily summaries.
Everything about private life, family and the personal-world features is left for a later Template or never moved. The private register must not move to any networked surface.

## Open questions for the owner

1. **What should move?** The assistant mixes work management with personal-life features. Which belong on Pooka's Assistant Team, and which stay where they are?
2. **Replace or run alongside?** Should Pooka host the live assistant, its rewrite, or both for a while? Is the rewrite already what runs, or still in progress?
3. **Does the live assistant stay one long session?** If chat with the Lead must feel like it, is a resumed session per message acceptable?
4. **The mandate.** Is "act after 4 hours of silence" something Pooka should support (a Decision with a default and a timer), given the hard line is out of scope for loosening? Does the mandate's expiry matter to keep?
5. **Delete, forms, accounts and keys, medical, family.** Should these be extra "always a Decision" classes in the Assistant Template, or should the pack declare them?
6. **Per-class permissions.** The mail-trash whitelist is something the owner granted class by class. Is that worth a core feature, or should it be a Decision per batch?
7. **Memory.** Is the 1,900-file vault something to import, or a new start with only Records seeded from the registry and preferences?
8. **Peer agent.** The second agent (on another machine) is part of the assistant's work. Is it a second Team, an Agent of the same Team, or out of scope?
9. **Channels.** Is Discord an acceptable owner channel in v0, or should the phone web app be the only one? The map says every Decision must reach the Person off-terminal.
10. **Credentials.** Which services must the first Assistant Team reach (Google, a hosted mailbox, GitHub, Discord)? Are Google OAuth scopes (read vs act) to be split as the rewrite does?
11. **Which is right on the disagreements?** Heartbeat cadence (hourly or 30 minutes), schedule counts, the extra approvals the assistant lists but the mandate file does not, and the toil sweep not in the index.
12. **Things I could not see** and need the owner to confirm: the live scheduler's current job list, which jobs are paused, what each costs per month, which jobs are actually used, how often alerts fire, and whether the bus store holds anything beyond what the vault summarises.
13. **Intent versus behaviour.** The vault says several things were "wrong for months" until measured. Which playbooks reflect what the owner wants today, and which are residue?
14. **Private register.** Confirm it stays out of any migration and that a Decision marked private must never render on a networked surface.
15. **Live state outside the vault.** Is the owner willing to export or re-create the scheduler jobs, the daemon config, the bus store's history and the harness config as part of a migration, or start clean?
16. **The assistant's pains.** Are the nine pains requirements for Pooka v0 (at least job files, postconditions and core-owned acks), or only nice to have?
