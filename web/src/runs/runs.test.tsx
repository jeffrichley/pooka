import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";
import type { Outcome, Run, TranscriptEvent } from "@/api/runs";
import { App } from "@/App";
import { Gallery } from "@/gallery/Gallery";
import {
  everyRun,
  longRun,
  runningRun,
  runsByOutcome,
  transcriptEvents,
} from "@/gallery/fixtures/runs";
import { research, shellPerson, shellTeams } from "@/gallery/fixtures/shell";
import { server } from "@/test/server";
import { runCost, runDuration } from "./format";
import { RunTranscript } from "./RunTranscript";
import { outcomeLooks } from "./run-row";

function serveRuns(
  runs: readonly Run[],
  events: readonly TranscriptEvent[] = [],
) {
  server.use(
    http.get("*/api/me", () => HttpResponse.json(shellPerson)),
    http.get("*/api/teams", () => HttpResponse.json(shellTeams)),
    http.get("*/api/teams/:team/runs", () => HttpResponse.json(runs)),
    http.get("*/api/runs/:run", ({ params }) => {
      const found = runs.find((run) => run.id === params.run);
      return found === undefined
        ? new HttpResponse(null, { status: 404 })
        : HttpResponse.json(found);
    }),
    http.get("*/api/runs/:run/transcript", () => HttpResponse.json(events)),
  );
}

function openApp(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

test("the Runs tab lists the Team's Runs in the order the API sent, with outcome, Agent, duration and cost", async () => {
  const [first, second] = [runsByOutcome.succeeded, runsByOutcome.failed];
  serveRuns([second, first]);

  openApp("/teams/Research/runs");

  const rows = await screen.findAllByRole("link", { name: /reader/ });
  expect(rows).toHaveLength(2);
  expect(rows[0]).toHaveTextContent("Failed");
  expect(rows[0]).toHaveTextContent("reader");
  expect(rows[0]).toHaveTextContent(`Duration ${runDuration(second) ?? ""}`);
  expect(rows[0]).toHaveTextContent(`Cost ${runCost(second)}`);
  expect(rows[1]).toHaveTextContent("Succeeded");
  expect(rows[1]).toHaveTextContent("Duration 3m 05s");
  expect(rows[1]).toHaveTextContent("Cost $0.04");
});

test.each(Object.keys(runsByOutcome) as Outcome[])(
  "a Run row shows the %s outcome in words",
  async (outcome) => {
    serveRuns([runsByOutcome[outcome]]);

    openApp("/teams/Research/runs");

    const row = await screen.findByRole("link", { name: /reader/ });
    expect(row).toHaveTextContent(
      new RegExp(outcome.replace("-", "[- ]"), "i"),
    );
  },
);

test("a Run that is still going says Running and has no duration yet", async () => {
  serveRuns([runningRun]);

  openApp("/teams/Research/runs");

  const row = await screen.findByRole("link", { name: /reader/ });
  expect(row).toHaveTextContent("Running");
  expect(row).toHaveTextContent("Duration Running");
});

test("a long Agent name and error keep the row to its own links", async () => {
  serveRuns([longRun]);

  openApp("/teams/Research/runs");

  expect(
    await screen.findAllByRole("link", { name: /a-very-long/ }),
  ).toHaveLength(1);
});

test("a Team with no Runs says so", async () => {
  serveRuns([]);

  openApp("/teams/Research/runs");

  expect(await screen.findByText("No Runs yet")).toBeVisible();
});

test("a Runs list that fails to load can be tried again", async () => {
  serveRuns(everyRun);
  server.use(
    http.get(
      "*/api/teams/:team/runs",
      () => new HttpResponse(null, { status: 500 }),
      {
        once: true,
      },
    ),
  );
  const user = userEvent.setup();
  openApp("/teams/Research/runs");

  expect(await screen.findByText("Couldn't load Runs")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Try again" }));

  expect(
    await screen.findAllByRole("link", { name: /reader/ }),
  ).not.toHaveLength(0);
});

test("opening a Run row shows its transcript, at an address of its own", async () => {
  serveRuns([runsByOutcome.succeeded], transcriptEvents);
  const user = userEvent.setup();
  openApp("/teams/Research/runs");

  await user.click(await screen.findByRole("link", { name: /reader/ }));

  expect(await screen.findByRole("list", { name: "Transcript" })).toBeVisible();
  expect(
    screen.getByText("Check the reading list and summarise what is new."),
  ).toBeVisible();
});

test("a Run's URL opens that Run directly, as on a reload or in a new tab", async () => {
  serveRuns([runsByOutcome.failed], transcriptEvents);

  openApp(`/teams/${research.name}/runs/${runsByOutcome.failed.id}`);

  expect(
    await screen.findByRole("heading", { level: 2, name: "reader" }),
  ).toBeVisible();
  expect(await screen.findByRole("list", { name: "Transcript" })).toBeVisible();
  expect(screen.getByText(/worker exited with code 1/)).toBeVisible();
  expect(
    screen.getByRole("link", { name: "Runs", current: "page" }),
  ).toBeVisible();
});

test("a Run's URL for a Run the Workspace does not have says so", async () => {
  serveRuns([]);

  openApp("/teams/Research/runs/nope");

  expect(await screen.findByText("No such Run")).toBeVisible();
});

test("each tool call is one line that expands to its input and output", async () => {
  serveRuns([runsByOutcome.succeeded], transcriptEvents);
  const user = userEvent.setup();
  render(
    <MemoryRouter>
      <RunTranscript runId={runsByOutcome.succeeded.id} />
    </MemoryRouter>,
  );

  const call = (await screen.findByText("Read")).closest("details");
  expect(call).not.toBeNull();
  if (call === null) return;
  expect(call).not.toHaveAttribute("open");
  expect(within(call).getByText("Read")).toBeVisible();

  await user.click(within(call).getByText("Read"));

  expect(call).toHaveAttribute("open");
  expect(within(call).getByRole("region", { name: "Input" })).toHaveTextContent(
    "reading-list.md",
  );
  expect(
    within(call).getByRole("region", { name: "Output" }),
  ).toHaveTextContent("Paper B");
});

test("a failed tool call is marked and its result is called an error", async () => {
  serveRuns([runsByOutcome.succeeded], transcriptEvents);
  const user = userEvent.setup();
  render(
    <MemoryRouter>
      <RunTranscript runId={runsByOutcome.succeeded.id} />
    </MemoryRouter>,
  );

  const call = (await screen.findByText("Bash")).closest("details");
  if (call === null) throw new Error("no tool call");
  expect(within(call).getByRole("img", { name: "Failed" })).toBeVisible();
  await user.click(within(call).getByText("Bash"));

  expect(within(call).getByRole("region", { name: "Error" })).toHaveTextContent(
    "404",
  );
});

test("a call with no result yet shows as running while the Run is going", async () => {
  serveRuns(
    [runningRun],
    [
      {
        kind: "tool_call",
        role: "assistant",
        tool: "Read",
        input: "{}",
        is_error: false,
      },
    ],
  );
  render(
    <MemoryRouter>
      <RunTranscript runId={runningRun.id} />
    </MemoryRouter>,
  );

  expect(await screen.findByRole("img", { name: "Running" })).toBeVisible();
});

test("a transcript with nothing in it says so", async () => {
  serveRuns([runsByOutcome.succeeded], []);
  render(
    <MemoryRouter>
      <RunTranscript runId={runsByOutcome.succeeded.id} />
    </MemoryRouter>,
  );

  expect(await screen.findByText("No transcript")).toBeVisible();
});

test("a transcript that fails to load can be tried again, and the Run stays", async () => {
  serveRuns([runsByOutcome.succeeded], transcriptEvents);
  server.use(
    http.get(
      "*/api/runs/:run/transcript",
      () => new HttpResponse(null, { status: 500 }),
      {
        once: true,
      },
    ),
  );
  const user = userEvent.setup();
  render(
    <MemoryRouter>
      <RunTranscript runId={runsByOutcome.succeeded.id} />
    </MemoryRouter>,
  );

  expect(await screen.findByText("Couldn't load the transcript")).toBeVisible();
  expect(
    screen.getByRole("heading", { level: 2, name: "reader" }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Try again" }));

  expect(await screen.findByRole("list", { name: "Transcript" })).toBeVisible();
});

test("message text from an Agent is shown as text, never as markup", async () => {
  serveRuns(
    [runsByOutcome.succeeded],
    [
      {
        kind: "message",
        role: "assistant",
        text: '<img src="https://example.test/x.png"> **bold**',
        is_error: false,
      },
    ],
  );
  render(
    <MemoryRouter>
      <RunTranscript runId={runsByOutcome.succeeded.id} />
    </MemoryRouter>,
  );

  expect(await screen.findByText(/<img src=/)).toBeVisible();
  expect(document.querySelector("img")).toBeNull();
});

test("the gallery's Run row section shows every outcome, and a Run still going", () => {
  render(
    <MemoryRouter initialEntries={["/gallery?frame"]}>
      <Gallery />
    </MemoryRouter>,
  );

  const section = screen.getByRole("region", { name: "Run row" });
  for (const outcome of Object.keys(outcomeLooks) as (Outcome | "running")[]) {
    expect(
      within(section).getAllByText(outcomeLooks[outcome].label).length,
    ).toBeGreaterThan(0);
  }
});

test("a Run's URL under another Team's name does not show the Run", async () => {
  serveRuns([runsByOutcome.succeeded], transcriptEvents);

  openApp(`/teams/Writing/runs/${runsByOutcome.succeeded.id}`);

  expect(await screen.findByText("No such Run")).toBeVisible();
  expect(screen.queryByRole("list", { name: "Transcript" })).toBeNull();
});
