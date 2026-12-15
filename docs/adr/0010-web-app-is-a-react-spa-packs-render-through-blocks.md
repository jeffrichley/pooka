# The web app is a React SPA; packs show UI only through blocks

The web app is a React single-page app (Vite, TypeScript, Tailwind, shadcn/ui) in `web/`, and FastAPI serves only a JSON API. Core screens are Pooka's own. A Tool pack, a Decision or a Record shows anything richer than text through a declarative **block schema** (markdown, key-value list, table, diff, link, image, buttons) that Pooka's components draw. No pack ships UI code in v0.

We chose blocks over the two common alternatives:

- **Packs ship code into the app** (Grafana and Backstage load plugin React modules). That means a build step per pack, third-party code running with full app trust, and a look that drifts pack by pack.
- **Packs serve their own pages in sandboxed iframes** (VS Code webviews, MCP Apps). Those are safe but look embedded, and theming falls to each pack.

Blocks keep every screen consistent and professional, and run no pack code in the browser.

## Consequences

- A pack that needs something blocks can't express needs a new block type, which is a core change. MCP Apps iframes are the later escape hatch for a pack that truly needs custom UI.
- A `web-check` recipe (npm lint, format-check, tsc, vitest, build) joins `just check`, as in other projects that have a React front end.
