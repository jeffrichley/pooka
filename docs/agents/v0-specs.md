# Writing the v0 child specs

Start each session with:

```
/mattpocock-skills:to-spec Write the next v0 child spec, following docs/agents/v0-specs.md
```

The parent is [v0 spec: Pooka runs two Teams unattended for a week](https://github.com/jeffrichley/pooka/issues/53). Its sub-issues S0-S11 start as **placeholders** and are written one at a time, just before each is built, so each spec reflects what the ones before it changed.

## Steps

1. **Pick the next placeholder.** Among #53's open sub-issues, in S-number order, take the first whose body still contains `**Placeholder.**` and that has no open blocker (`gh issue view <n> --json blockedBy`). If the first placeholder is still blocked, stop and tell the owner which spec blocks it. Done when you have one issue number and have named it to the owner.
2. **Gather.** Read:
   - the placeholder
   - every issue under its **Draws on**, with the resolution comment of each
   - the ADRs it lists
   - `GLOSSARY.md`
   - #53
   - every closed S-spec before it, and what actually shipped for them: code on `main`, and findings under `docs/research/`

   Done when you can say where shipped work has changed this spec's plan, or that it hasn't.
3. **Work the focus** for this spec, under [Focus per spec](#focus-per-spec). Every question there is answered in the spec, or raised with the owner as an open question.
4. **Check seams** with the owner, as `to-spec` asks.
5. **Write the spec into the placeholder's body.** Use the same issue: its parent link and blocking stay as they are.
   - Keep the first line (`Part of #53. Estimate: ...`) and update the estimate if the work grew or shrank.
   - Then use `to-spec`'s template, plus a final **Manual test script** section. That section is numbered steps the owner runs by hand in the browser or on the phone, naming concrete fixtures: which test repo, which Gmail account, which page.
   - Labels: `spec` only. Triage labels go on the tickets `/to-tickets` makes later.
6. **Ripple forward.** If this spec moved work into or out of a later placeholder, edit that placeholder's Scope line. If the total estimate changed, update #53's table. Done when every later placeholder's Scope is true again.

The spec is finished when its body has every template section and a Manual test script, and no `**Placeholder.**` marker. Tell the owner the next step is `/to-tickets` on this issue.

## Focus per spec

**S0 spikes.** Each spike gets a question, a pass/fail result that ends it, and its throwaway home (`research/*` branch, findings in `docs/research/`). Spell out the Gmail test's day-1 setup, since it needs 7 calendar days. Also cover: the Seatbelt canary's exact attempts (reads under `~/.pooka/state`, env dump, child processes); what "compaction control" means for a resumed Lead session; and which Exa terms clause decides the storage rule. For each spike, say which later spec changes if it fails.

**S1 walking skeleton.** The first tables: Workspace, Person, Team, Agent, Schedule, Run, with `workspace_id` and composite keys from day one. Cover:
- the `~/.pooka` layout
- launchd install and uninstall
- how the tailnet identity binds the Person on first sign-in
- the Run subprocess contract with the runtime seam
- what a stored transcript and cost look like
- the handbook gate and CI for the repo's first code

**S2 design system.** Cover:
- the token set and how a raw value is caught by the gate
- the block schema's first block types
- the gallery's fixture states
- phone-first layout rules
- which shell frames exist empty until later specs fill them

Use the web app prototype from [Web app: every screen and how you move between them](https://github.com/jeffrichley/pooka/issues/29).

**S3 the gate.** Cover:
- where the MCP proxy sits between the SDK subprocess and packs
- the call lifecycle states
- grant checks
- how a held Hard-line call is stored and replayed verbatim
- how a Secret reaches a pack without entering the Run
- the fake pack's tools and the contract tests every pack must pass
- Decision shape, timed Decisions, and the re-ask-three-times-then-park rule

**S4 Messages.** Cover:
- Message as a tool behind the gate
- how a Message wakes its recipient (a core wake, ADR 0003)
- how the Lead is told
- where Messages show in chat
- how grants are stored so the cross-Team grant can be made a Change in S6

**S5 Lists, Records graph, Recall.** Cover:
- the storage shape for Items, Entities and Links
- supersede-never-edit
- the Recall algorithm and its budget
- the Notice for anything dropped
- the Lessons Record fields

Recall is critical: the spec includes a Recall eval set (wake reason → expected Items) and the bar it must pass.

**S6 Changes and Page.** Cover:
- a Change's stored shape and diff
- how every shape-editing path is forced through a Change, plus the test that proves it
- revert as a new Change
- the Page widget declaration rendered through the block schema
- moving tools on or off the Hard line, and granting Lead ↔ Lead messaging, as Changes

**S7 mount and blank Template.** Cover:
- a Template's data shape
- init, configure and specialize as one flow ending in one Change
- the configure form built from pack manifests
- the Connection test contract, daily retest, and pause-plus-Decision on failure
- rotating a Secret without a Change

The blank Template needs evals for the Lead's prompting (plain-words request → proposed Team) and a bar.

**S8 Briefing.** Cover:
- the Template's Agents, Schedules, Lists and Page
- the Web/Exa pack under S0's storage rule
- the Google pack's tools and their Hard-line settings (Briefing grants read only)
- the Files pack
- the watch Check and when a threshold hit becomes a Decision

**S9 Code.** Cover:
- the GitHub App manifest flow over Funnel
- webhook verification and tokened URLs
- the backstop Check
- GitHub issues as an outside-backed Queue
- the Reviewer's Playbook
- merge on the Hard line
- Proofs for the Implementer
- Implementer confinement as S0 found it

**S10 hardening.** Cover:
- Proofs across both Templates
- retries as unfinished wakes
- Notices
- SSE events for the Live now strip
- downtime recorded on restart
- the cost display toggle
- the sleep assertion's lifetime

Check every item against the week test in #53: anything that could fail the week unattended belongs here.

**S11 dogfood week.** Cover:
- the day-0 setup on the dogfood host
- the daily log format
- what counts as a failing event (from #53)
- how a fix restarts the clock

There are no tickets beyond bug fixes.
