# The Hard line is set per tool, by the pack and the Person, not by the core

Whether calling a tool needs a Decision is declared by the tool's Tool pack and can be changed by the Person, per tool and per Team, as a Change: anywhere from every tool on the Hard line to none. The core keeps no list of effect classes and sets no defaults; it only enforces each tool's current setting. When a tool on the Hard line is called, by an Agent or a Chore, the core holds that exact call as a Decision, with a plain-words description the pack supplies, and on approval runs that same call, never a regenerated one. We chose this over a fixed core rule (spending, publishing and messaging outside always a Decision, from per-tool effect classes), because what counts as risky depends on the tool and on the Person, the core cannot judge it without knowing the domain (ADR 0001), and the Person should be able to give a Team full parity with themselves.

## Consequences

- This reverses the 2026-12-13 ruling that the Hard line is a core rule, not a per-Team setting. What stays out of scope is a Team earning autonomy on its own record, without the Person moving the tool.
- Moving a tool on or off the Hard line is a Change (ADR 0002): logged, and a Decision when the Lead proposes it, so a Team cannot loosen its own limits.
- A pack's settings are part of the pack's design. A pack that leaves a risky tool off the Hard line is that pack's bug, not the core's.
- Topic rules (health, family, employer work) are not enforceable by the core; they live in a Template's instructions, or in a pack whose tools are on the Hard line.
- A held call fails, rather than being retried by a model, if it can no longer run as approved; the result goes to the Lead as an Item. Runs still never wait on a Decision (ADR 0003).
- Model and runtime cost are bounded by caps, not by the Hard line.
