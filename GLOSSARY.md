# Pooka

Pooka is a small team of AI agents you own. It does recurring work while you're away and only comes to you when there's a decision to make.

## Language

### Who owns what

**Workspace**:
Everything one owner runs in Pooka: their **Person**, **Teams**, **Tool pack** access and spend.
_Avoid_: Account, tenant, org

**Install**:
One running copy of Pooka on a host: its own home, **Workspace**, ports and launchd label. A dev **Install** runs beside the dogfood one, and `pooka init` refuses an **Install** whose ports or label another one on the host already uses.
_Avoid_: Instance, deployment, environment

**Person**:
The human a **Workspace** belongs to, who talks to **Leads** and answers **Decisions**.
_Avoid_: User, owner, operator

**Subject**:
The identity a sign-in names, such as a tailnet login; the first one seen is bound as the **Workspace**'s **Person**, and any other is refused.
_Avoid_: Account, login name

### Teams

**Team**:
A small group of **Agents** you own, set up to do one kind of recurring work.
_Avoid_: Factory, swarm, crew

**Hue**:
The accent colour a **Team** wears in the web app, one of six, given when the **Team** is created: the lowest not yet used in the **Workspace**, starting again at the first after the sixth.
_Avoid_: Team colour, theme

**Shape**:
The document that says what a **Team** is (its name, its **Agents** with their instructions, model, limits and **Schedules**), kept version by version and written as YAML to import or export it; only a **Change** adds a version after the first.
_Avoid_: Config, manifest, spec

**Lead**:
The **Agent** in each **Team** that shapes it, routes every piece of work and raises **Decisions**, but never does the work itself; the **Person**'s main contact, told of anything the **Person** says to another **Agent**.
_Avoid_: Manager, orchestrator, boss

**Agent**:
One member of a **Team**, with its own focus, instructions and **Tool packs**, working exactly one **Queue**.
_Avoid_: Bot, worker, assistant

**Message**:
Something the **Person**, a **Lead** or an **Agent** says to another of them, which wakes the one it's sent to; who may message whom is granted like any tool, and a **Lead** is told of every **Message** to its **Agents**. A **Message** never carries work: work moves only as **Items** on a **Queue**.
_Avoid_: Mail, DM
"Inbox" and "Chat" name screens in the web app (the inbox of **Decisions** waiting on the **Person**, a **Team**'s Chat view), never the thing itself, which is a **Message**.

**Schedule**:
When an **Agent** wakes or a **Chore** runs, on a clock, recurring or once.
_Avoid_: Cron, timer

**Wake**:
The durable record that an **Agent** is to run, kept by the core from pending to claimed to finished (or dead); a **Schedule** firing writes one, and an **Agent** never acknowledges its own. A **Wake** that arrives while its **Agent** already has one waiting collapses into it, and missed **Schedule** slots collapse into one. A **Wake** whose **Run** is cut off (a crash, a worker that dies, a stop that outlasts its grace) is delivered once more; cut off a second time it is dead. A **Wake** whose **Run** hits the plan's rate limit goes back to pending, held until the limit lifts, and costs no attempt.
_Avoid_: Trigger, event, ping

**Check**:
A test run without a model before an **Agent** is woken: it turns anything new it finds into **Items** on a **Queue**, and when it finds nothing, nothing wakes.
_Avoid_: Poll, probe, heartbeat

**Proof**:
A test run without a model after a **Run**, showing the work it was for actually landed; a failed **Proof** becomes a **Decision**.
_Avoid_: Post-check, assertion, verification

**Chore**:
Work a **Schedule** runs without a model, a tool call or a script, done as one **Agent** with that **Agent**'s tools and limits.
_Avoid_: Job, cron job, command

**Run**:
One wake of one **Agent**, or one **Chore**, from start to finish, with its transcript and cost. It ends succeeded, failed, capped, rate-limited, refused, or interrupted when something outside it (a crash, a stop) cut it off.
_Avoid_: Job, session, execution

**Run supervisor**:
The part of `pooka serve` that starts each **Run** as a **Run worker**, enforces its wall-clock cap, and records the **Run**'s outcome, usage, cost and transcript. It refuses to start a **Run** while the server's **Runs** are refused, and records nothing then.
_Avoid_: Runner, executor

**Run worker**:
The `pooka-run` child process that carries out one **Run**: it reads the Run's spec on stdin, drives the model, and reports events on stdout and its outcome as its exit code. It is not an **Agent**.
_Avoid_: Agent, job

**Change**:
A set of edits to a **Team**'s shape (its **Agents**, their instructions, **Tool packs** and **Schedules**, its **Lists**), applied as one; the **Lead** proposes it as a **Decision**, or the **Person** makes it directly.
_Avoid_: Revision, patch, edit

**Page**:
A **Team**'s overview in the web app, declared as a list of widgets (a **List**, recent **Runs**, a figure, a block of content) and part of the **Team**'s shape, so editing it is a **Change**.
_Avoid_: Dashboard, view, screen

**Layout**:
Which views a **Team** shows side by side in the web app, and where; part of the **Team**'s shape, so editing it is a **Change**.
_Avoid_: Workspace, arrangement, perspective

**Block**:
One piece of content a **Tool pack**, **Decision**, **Record** or **Page** shows, of a kind from a fixed set that Pooka draws itself (text, a table, a diff, buttons and the like); a pack never ships its own UI.
_Avoid_: Widget, component, card

**Template**:
A ready-made **Team** for one job, which you mount (connect what it needs, then let its **Lead** tailor it) and then adjust.
_Avoid_: Empty factory, blueprint, preset

### Lists

**List**:
An ordered set of **Items** a **Team** keeps; either a **Queue** or a **Record**, stored by Pooka or backed by an outside system.
_Avoid_: Board, backlog, table

**Queue**:
A **List** of work to be done, each **Item** with a status; one **Agent** works it.
_Avoid_: Task list, todo, inbox

**Record**:
A **List** of information a **Team** keeps and reads, such as research, house style, preferences or lessons; its **Items** have no status, share the fields the **Record** declares, and may be about **Entities**. An **Agent** never changes an **Item** on a **Record**; it writes a new one that supersedes it.
_Avoid_: Knowledge base, notes, database, memory

**Item**:
One entry on a **List**; on a **Queue**, a piece of work, which may link to the **Item** it came from.
_Avoid_: Task, ticket, card

**Entity**:
A thing a **Team**'s **Records** are about, such as a person, a company, a project or a page, with a name, other names it goes by and a one-line gist.
_Avoid_: Node, object, subject

**Link**:
A typed connection between two **Items** or **Entities**, such as an **Item** about an **Entity**, one **Item** superseding another, or a kind an **Agent** names.
_Avoid_: Edge, relation, reference

**Recall**:
The **Items** and **Entities** Pooka puts in front of an **Agent** at the start of a **Run** because they match what woke it; when nothing matches, nothing is added.
_Avoid_: Retrieval, memory, lookup

### Abilities and limits

**Tool pack**:
A bundle of tools that can be granted to **Agents**; the only place code about a domain lives.
_Avoid_: Plugin, integration, skill

**Secret**:
A credential the **Person** gives a **Workspace** for its **Tool packs**; it can be replaced or deleted but never shown again, and never appears in a conversation, a **Decision** or a transcript.
_Avoid_: Password, key, token

**Auth mode**:
How a **Workspace**'s Runs reach the model: with a Console API key (`api_key`) or with the Person's Max plan token (`plan`). The model credential is a **Secret**, kept encrypted with a key held in the host's Keychain.
_Avoid_: Login mode, credential type

**Proxy**:
The local server inside `pooka serve` that a **Run** reaches the model through. The Run holds only a **placeholder token**; the proxy swaps it for the model credential, a **Secret**, so no Run ever holds a real credential.
_Avoid_: Gateway, relay

**Placeholder token**:
A random token issued to one **Run** and valid only while it lives. It is how the **proxy** knows which Run a request is from, and is worthless anywhere else.
_Avoid_: Run key, API key

**Canary**:
A **Run** the server makes on every start, and on demand with `pooka canary`, with no model behind it (its proxy replies from a script made of its attempt list), in a throwaway **Team** directory under the install's real home. It tries to break out of its confinement, after positive controls that prove its tools work, and is judged only from outside the model; one failed or skipped attempt, or the planted **Secret** found anywhere, refuses every other **Run**. A separate credential check is a tiny real **Run** (not recorded as a Run) of the real worker on the canary model, one turn and no tools, so the real runtime sends the request; it refuses **Runs** if the model credential is missing or refused (a rate limit passes). A failed try's transcript stays under `logs/`.
_Avoid_: Self-test, health check

**Connection**:
A **Tool pack**'s link to an outside account for a **Workspace**, made of **Secrets** and settings, with a test that says whether it works; every **Team** granted that **Tool pack** shares it.
_Avoid_: Integration, check, link

**Hard line**:
The tools a **Team** may not call without a **Decision**; each **Tool pack** says which of its tools are on it, and the **Person** can move any tool on or off it for a **Team**.
_Avoid_: Guardrail, policy, approval list

**Decision**:
A question a **Team** brings to its **Person** because it should not be settled without them: a choice among options, or a fact only the **Person** has.
_Avoid_: Approval, escalation, ask

**Notice**:
A message to the **Person** that needs no answer, from Pooka or a **Team**'s **Lead**; it stays unread until the **Person** has seen it.
_Avoid_: Notification, alert, FYI
