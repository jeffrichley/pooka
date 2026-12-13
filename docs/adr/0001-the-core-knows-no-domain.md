# The core knows no domain

Pooka's core is Workspace, Person, Team, Lead, Agent, List (Queue and Record), Item, Schedule, Run, Decision, Tool pack and the Hard line, and nothing about any kind of work. Everything about a domain lives in two places: a **Template**, which is data only (the Lead's instructions, Agents, Lists, Schedules and the Tool packs it needs), and **Tool packs**, which hold all the code. We chose this over Templates that carry code, which would ship faster but let domain logic leak into the core and break the promise that one core runs a Code Team, a Books Team, an Etsy Team and an Assistant alike.

## Consequences

- A new kind of work means a new Template and perhaps a Tool pack, never a core change.
- Agents never hand work to each other: an Agent reports back to its Lead, and the Lead decides what comes next. Routing is the Lead's judgment, not core logic.
- Every core entity hangs off a Workspace; there are no global singletons. That keeps hosting many Workspaces possible later. v0 has one Workspace and one Person.
