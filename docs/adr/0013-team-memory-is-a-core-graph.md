# What a Team remembers is a graph of Records in the core, not a memory pack

A Team keeps what it learns in its Records, and v0 makes Records a graph the core owns: each Record declares its Items' fields, Items can be about **Entities** (people, companies, projects, pages), and typed **Links** join Items and Entities. At the start of every Run the core adds context in a fixed order: the Records the Agent's shape preloads, in their declared order, then **Recall**, the cards whose Entity names, other names or text match what woke the Run. All of it fits within a budget. We chose this over a separate memory Tool pack, which would have kept the core smaller, and over flat Records plus files, because a Team's value grows from what it remembers. The model for this is the owner's existing assistant, whose store of entities, typed records, links and recall is the part that works, and Recall can't live outside the core that starts every Run. A graph says nothing about any domain, so ADR 0001 holds.

## Consequences

- A session is never memory. The Lead's resumed session is a cache that resets on a Change, at a size limit or after 7 days, and Agents start fresh, so anything worth keeping is written to a Record or a Team file during the Run.
- Agents never edit or delete an Item. They write one that supersedes it, and the superseded Item leaves Recall. Only the Person edits or deletes Items, directly, in the web app; that is data, not a Change.
- A Record is a kind. Adding one is a Change (ADR 0002), so Agents can't multiply kinds. Each Agent's grant on each Record is read or read-write.
- The graph is per Team in v0. Entities carry `workspace_id`, so a shared Workspace graph is a migration later, not a redesign.
- When the context goes over budget, whole Items are dropped from the end and a Notice names them. Nothing is cut silently, and preload order decides what survives.
- Search is SQLite full-text over Items, Entities and transcripts. There are no embeddings in v0; semantic matching can sit behind a seam later.
- Working notes and page snapshots are files in the Team directory, through the Files pack, not Records.
- Hygiene (merging duplicates, flagging stale Items) is out of v0.
