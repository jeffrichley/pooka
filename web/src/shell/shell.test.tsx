import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";
import { App } from "@/App";
import {
  research,
  shellPerson,
  shellTeams,
  writing,
} from "@/gallery/fixtures/shell";
import { server } from "@/test/server";
import { setViewport } from "@/test/viewport";
import {
  inboxEmpty,
  teamSections,
  teamViewEmpty,
  teamViewLabels,
  teamViews,
  workspaceSections,
} from "./copy";

function signIn(teams: readonly object[] = shellTeams) {
  server.use(
    http.get("*/api/me", () => HttpResponse.json(shellPerson)),
    http.get("*/api/teams", () => HttpResponse.json(teams)),
    http.get("*/api/teams/:team/runs", () => HttpResponse.json([])),
  );
}

function openApp(path = "/") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const noScreenSays = /coming soon|\bS\d+\b|#\d+|not built/i;

test("home is the inbox, and it says no Decisions are waiting", async () => {
  signIn();

  openApp();

  expect(
    await screen.findByRole("heading", { level: 1, name: "Inbox" }),
  ).toBeVisible();
  expect(screen.getByText(inboxEmpty.waiting.title)).toBeVisible();
});

test("the inbox has a Waiting filter, on at first, and an All filter", async () => {
  signIn();
  const user = userEvent.setup();
  openApp();

  const waiting = await screen.findByRole("button", { name: "Waiting" });
  expect(waiting).toHaveAttribute("aria-pressed", "true");

  await user.click(screen.getByRole("button", { name: "All" }));

  expect(waiting).toHaveAttribute("aria-pressed", "false");
  expect(screen.getByText(inboxEmpty.all.title)).toBeVisible();
});

test("the Teams list comes from the API, one link per Team", async () => {
  signIn();

  openApp();

  const nav = await screen.findByRole("navigation", { name: "Workspace" });
  for (const team of shellTeams) {
    expect(
      await within(nav).findByRole("link", { name: team.name }),
    ).toBeVisible();
  }
});

test("each Team's chip wears the hue the API gave it", async () => {
  signIn([
    { ...research, hue: 4 },
    { ...writing, hue: 2 },
  ]);

  openApp();

  const first = await screen.findByRole("link", { name: research.name });
  const second = screen.getByRole("link", { name: writing.name });
  // The hue is a class, and the class is the rule: it is what paints the chip.
  expect(first.querySelector(".bg-team-4")).not.toBeNull();
  expect(second.querySelector(".bg-team-2")).not.toBeNull();
});

test("a Workspace with no Teams says so", async () => {
  signIn([]);

  openApp();

  expect(await screen.findByText("No Teams yet")).toBeVisible();
});

test("a Teams list that fails to load can be tried again", async () => {
  server.use(
    http.get("*/api/me", () => HttpResponse.json(shellPerson)),
    http.get("*/api/teams", () => new HttpResponse(null, { status: 500 }), {
      once: true,
    }),
    http.get("*/api/teams", () => HttpResponse.json(shellTeams)),
  );
  const user = userEvent.setup();
  openApp();

  await user.click(await screen.findByRole("button", { name: "Try again" }));

  expect(
    await screen.findByRole("link", { name: research.name }),
  ).toBeVisible();
});

test("a Team opens on its Page tab, with all six views as tabs", async () => {
  signIn();

  openApp("/teams/Research");

  const tabs = await screen.findByRole("navigation", { name: "Team views" });
  expect(
    within(tabs)
      .getAllByRole("link")
      .map((tab) => tab.textContent),
  ).toEqual(teamViews.map((view) => teamViewLabels[view]));
  expect(
    await within(tabs).findByRole("link", { name: "Page", current: "page" }),
  ).toBeVisible();
  expect(await screen.findByText(teamViewEmpty.page.title)).toBeVisible();
});

test.each(["chat", "lists", "runs", "changelog"] as const)(
  "the %s tab has a product empty state",
  async (view) => {
    signIn();
    const user = userEvent.setup();
    openApp("/teams/Research");

    await user.click(
      await screen.findByRole("link", { name: teamViewLabels[view] }),
    );

    expect(await screen.findByText(teamViewEmpty[view].title)).toBeVisible();
    expect(screen.getByText(teamViewEmpty[view].description)).toBeVisible();
  },
);

test("a Team's settings are a left-nav list of sections", async () => {
  signIn();
  const user = userEvent.setup();
  openApp("/teams/Research/settings");

  const list = await screen.findByRole("navigation", {
    name: "Team settings sections",
  });
  expect(
    within(list)
      .getAllByRole("link")
      .map((link) => link.textContent),
  ).toEqual(teamSections.map((section) => section.label));

  await user.click(within(list).getByRole("link", { name: "Tool packs" }));

  const section = teamSections.find((s) => s.id === "tool-packs");
  expect(await screen.findByText(section?.empty.title ?? "")).toBeVisible();
});

test("a Team's General settings show its Lead and Agents", async () => {
  signIn();

  openApp("/teams/Planning/settings/general");

  expect(await screen.findByText("lead, scheduler, scribe")).toBeVisible();
});

test("Workspace settings are a left-nav list of sections, with the gallery link kept", async () => {
  signIn();
  const user = userEvent.setup();
  openApp("/settings");

  const list = await screen.findByRole("navigation", {
    name: "Workspace settings sections",
  });
  expect(
    within(list)
      .getAllByRole("link")
      .map((link) => link.textContent),
  ).toEqual([
    ...workspaceSections.map((section) => section.label),
    expect.stringContaining("Gallery"),
  ]);

  await user.click(within(list).getByRole("link", { name: /Gallery/ }));

  expect(await screen.findByRole("heading", { name: "Gallery" })).toBeVisible();
});

test("Workspace settings show who is signed in", async () => {
  signIn();

  openApp("/settings/general");

  expect(await screen.findByText(shellPerson.subject)).toBeVisible();
});

test.each([
  ["Secrets", "/secrets"],
  ["New Team", "/new-team"],
])("the %s frame has an empty state", async (name, path) => {
  signIn();

  openApp(path);

  expect(await screen.findByRole("heading", { level: 1, name })).toBeVisible();
  expect(screen.getByText(/^No /)).toBeVisible();
});

test("the sidebar reaches Secrets, new Team and Workspace settings", async () => {
  signIn();
  const user = userEvent.setup();
  openApp();
  const nav = await screen.findByRole("navigation", { name: "Workspace" });

  await user.click(within(nav).getByRole("link", { name: "Secrets" }));
  expect(await screen.findByRole("heading", { name: "Secrets" })).toBeVisible();

  await user.click(within(nav).getByRole("link", { name: "New Team" }));
  expect(
    await screen.findByRole("heading", { name: "New Team" }),
  ).toBeVisible();

  await user.click(
    within(nav).getByRole("link", { name: "Workspace settings" }),
  );
  expect(
    await screen.findByRole("heading", { name: "Workspace settings" }),
  ).toBeVisible();
});

test("an unknown Team says so, with a way home", async () => {
  signIn();

  openApp("/teams/nobody");

  expect(await screen.findByText("No such Team")).toBeVisible();
  expect(screen.getByRole("link", { name: "Back to the inbox" })).toBeVisible();
});

test.each([
  "/",
  "/teams/Research/page",
  "/teams/Research/chat",
  "/teams/Research/lists",
  "/teams/Research/runs",
  "/teams/Research/changelog",
  "/teams/Research/settings",
  "/teams/Research/settings/hard-lines",
  "/secrets",
  "/new-team",
  "/settings",
  "/settings/connections",
])("%s shows no coming soon and no spec number", async (path) => {
  signIn();
  openApp(path);
  await screen.findByRole("heading", { level: 1 });

  expect(document.body.textContent).not.toMatch(noScreenSays);
});

test("the top bar keeps a hidden place for the Live now strip and spend today", async () => {
  signIn();

  openApp();

  const slot = await screen.findByTestId("top-bar-live-now");
  expect(slot).toBeInTheDocument();
  expect(slot).not.toBeVisible();
});

test("there is no jump-to search in the shell", async () => {
  signIn();

  openApp();
  await screen.findByRole("heading", { level: 1, name: "Inbox" });

  expect(screen.queryByRole("searchbox")).toBeNull();
  expect(screen.queryByRole("search")).toBeNull();
  expect(screen.queryByText(/jump to|\bsearch\b/i)).toBeNull();
});

test("the Teams drawer opens from the top bar, lists the Teams and closes on a choice", async () => {
  setViewport(390);
  signIn();
  const user = userEvent.setup();
  openApp();

  await user.click(await screen.findByRole("button", { name: "Teams" }));
  const drawer = screen.getByRole("dialog", { name: "Teams" });
  await user.click(
    await within(drawer).findByRole("link", { name: research.name }),
  );

  expect(screen.queryByRole("dialog")).toBeNull();
  expect(
    await screen.findByRole("heading", { level: 1, name: research.name }),
  ).toBeVisible();
});

test("the Teams drawer closes on Escape", async () => {
  setViewport(390);
  signIn();
  const user = userEvent.setup();
  openApp();
  await user.click(await screen.findByRole("button", { name: "Teams" }));

  await user.keyboard("{Escape}");

  expect(screen.queryByRole("dialog")).toBeNull();
});

test("the Teams button says whether the drawer is open", async () => {
  setViewport(390);
  signIn();
  const user = userEvent.setup();
  openApp();
  const button = await screen.findByRole("button", { name: "Teams" });
  expect(button).toHaveAttribute("aria-expanded", "false");

  await user.click(button);

  expect(button).toHaveAttribute("aria-expanded", "true");
});

test("closing the Teams drawer gives focus back to the menu button", async () => {
  setViewport(390);
  signIn();
  const user = userEvent.setup();
  openApp();
  const button = await screen.findByRole("button", { name: "Teams" });
  await user.click(button);

  await user.keyboard("{Escape}");

  expect(button).toHaveFocus();
});
