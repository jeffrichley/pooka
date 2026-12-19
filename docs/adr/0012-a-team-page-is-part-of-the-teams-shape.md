# A Team's Page is declared as widgets and is part of the Team's shape

Each Team has one **Page**, its overview in the web app. The Page is not code: it is a list of widgets that a Template declares and the Lead or the Person changes, such as a Queue, a Record, a figure, recent Runs or a block of content. Pooka's own components draw every widget, as they draw blocks (ADR 0010). The Page is part of the Team's shape, so editing it is a Change (ADR 0002): a Decision when the Lead proposes it, logged in the changelog, and reverted by a new Change. That lets each Team show what matters for its work (open PRs and merge rate for Code; today's brief and the watches for Briefing) without any Team-specific UI code, and keeps the core free of any domain (ADR 0001).

The rest of the app stays hand-built in v0: the inbox, chat, Runs and transcripts, the changelog, Secrets and settings. Defining every screen as data was rejected: it costs more and buys v0 nothing.

## Consequences

- v0 has exactly one Page per Team. More Pages per Team, or Pages outside a Team, need a new decision.
- Widgets are a core vocabulary like blocks: a widget the core lacks is a core change. A widget reads only what the Team can already see (its Lists, Runs, Decisions) or what a pack tool returns as blocks.
- Templates ship a default Page; mounting a Template creates it as part of the mounting Change.
- The web app's navigation (settled in [Web app: every screen and how you move between them](https://github.com/jeffrichley/pooka/issues/29)): an inbox of Decisions and Notices is home; each Team has tabs (Page, Chat, Lists, Runs, Changelog, Settings) with Decisions also inline in its Lead chat; a Live now strip and a jump-to search sit on top.
- Amended while specifying the design system ([S2](https://github.com/jeffrichley/pooka/issues/56)): on a laptop the app has three slots side by side, and any view (the Teams list, the inbox, a Team's Page, Chat, Lists, Runs, a transcript, Changelog or Settings) can sit in any slot. Which view is where, and which side panes start open, is the Team's **Layout**: part of its shape like the Page, so editing it is a Change, the Person's directly and the Lead's as a Decision, and a Template ships a default. Pane widths are the browser's own view state, not shape. A phone stays one column with tabs.
