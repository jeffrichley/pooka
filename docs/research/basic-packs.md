# Basic packs: what a first non-code Team should be able to do

Question: once Books and Etsy move to their own repo, which small, credential-light Tool packs prove Pooka's core on a second v0 Team? Researched 2026-12-14.

## Sources

- IndyDevDan, *Tiny Software Factories*, lessons 1-4 (local reference pack, summarised in our own words).
- Virtual-assistant task lists and AI-assistant use-case pages (vendor and press pages, so intent rather than measured use):
  - Wishup, What tasks should I delegate to a virtual assistant: https://www.wishup.co/query/what-tasks-should-i-delegate-to-a-virtual-assistant
  - Hubstaff, Virtual assistant tasks: https://hubstaff.com/blog/virtual-assistant-tasks/
  - TimeEtc, 20 personal tasks to offload to a virtual assistant: https://www.timeetc.com/resources/how-to-use-a-virtual-assistant/20-personal-tasks-to-offload-to-a-virtual-assistant
  - EntreResource, Virtual Assistant Tasks: What to Delegate and What to Keep: https://entreresource.com/virtual-assistant-tasks/
  - Wing Assistant, 40 Virtual Assistant Tasks: https://wingassistant.com/blog/40-virtual-assistant-tasks/
  - Hostinger, How to build an AI email assistant with OpenClaw: https://www.hostinger.com/tutorials/how-to-build-ai-email-assistant-openclaw/
  - Serif, OpenClaw use cases: https://www.serif.ai/openclaw
  - Tom's Guide, 7 boring jobs you can hand to an AI agent tonight: https://www.tomsguide.com/ai/7-boring-jobs-you-can-hand-to-an-ai-agent-tonight-number-4-is-my-personal-favorite
  - Goose (Block), 5 boring tasks I gave to my AI agent: https://dev.to/blockopensource/5-boring-tasks-i-gave-to-my-ai-agent-today-that-saved-me-hours-45ef

## The course

No non-software Team is built in the course. The demos are an empty single-agent template, an analytics agent over a codebase, a small architecture-planning team with a Lead, a meta team that manages other teams, and a notes team (capture, curate, reference). The abilities they use are model-only writing, pages the agent owns, decision cards, scheduled prompts, team chat, traces and cost, and self-configuration, all of which Pooka's core already has as Records, Decisions, Schedules, Runs and Changes. Email, calendar, GitHub, web fetch and phone notifications are only mentioned, never shown.

## What people hand an assistant

Most common small recurring tasks: inbox triage, a morning briefing, drafting routine replies, follow-up reminders, meeting prep, research or news digests, watching a page or a price, tracking renewals, a weekly status note. Guides most often say to start with a morning briefing, because it needs only read access.

Abilities by how many of those tasks need them: notifying the person, email read, web fetch and search, local files, calendar read, the clock, email draft, a spreadsheet, email send, calendar write, RSS, payments. Web fetch, search (apart from an API key), RSS, local files and the clock need no account; with them alone a Team can do digests, page and price watching and a daily review.

People keep sign-off on sending, paying and deleting; reading, summarising and notifying run on their own.

## Recommendation

A **Briefing Team** as the second v0 Team: a morning brief and a weekly research digest written as Records, and a watch list of pages and prices where a Check wakes an Agent only on a change; any send or buy is a Decision. Its packs:

1. **Web**: fetch a page, search, read RSS. The search key exercises Secret injection.
2. **Files**: read and write in the Team's own directory (ADR 0005). A pack, not core, so the core stays domain-free (ADR 0001).
3. **Email** (Google's MCP server, already planned for the Assistant): read, draft, archive, and send on the Hard line, which exercises a held call run verbatim on approval (ADR 0006).
4. **Fake pack** for contract tests, no outside service.

It touches every core seam (Schedule, Check, Record, Secret, Hard line, Decision) with no platform-approval risk.
