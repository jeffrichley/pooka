import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";
import { App } from "@/App";
import { runsByOutcome, transcriptEvents } from "@/gallery/fixtures/runs";
import { shellPerson, shellTeams } from "@/gallery/fixtures/shell";
import { server } from "@/test/server";
import { setViewport } from "@/test/viewport";
import { runTranscriptEmpty, teamViewEmpty } from "./copy";
import { slotPrefsKey } from "./slot-prefs";

const laptop = 1280;
const narrowLaptop = 1000;
const phone = 390;

function signIn() {
  server.use(
    http.get("*/api/me", () => HttpResponse.json(shellPerson)),
    http.get("*/api/teams", () => HttpResponse.json(shellTeams)),
    http.get("*/api/teams/:team/runs", () =>
      HttpResponse.json([runsByOutcome.succeeded]),
    ),
    http.get("*/api/runs/:run", () =>
      HttpResponse.json(runsByOutcome.succeeded),
    ),
    http.get("*/api/runs/:run/transcript", () =>
      HttpResponse.json(transcriptEvents),
    ),
  );
}

function openApp(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

async function openTeam(path = "/teams/Research/page", width = laptop) {
  setViewport(width);
  signIn();
  openApp(path);
  await screen.findByRole("heading", { level: 1 });
  return screen.getByRole("region", { name: "Centre slot" });
}

function stored(): unknown {
  return JSON.parse(localStorage.getItem(slotPrefsKey) ?? "null");
}

// The slots on a laptop

test("from 1280px a Team has the Teams list on the left, its tab in the centre and the Lead's chat on the right", async () => {
  const centre = await openTeam();

  const left = screen.getByRole("region", { name: "Left slot" });
  const right = screen.getByRole("region", { name: "Right slot" });
  expect(
    await within(left).findByRole("link", { name: "Writing" }),
  ).toBeVisible();
  expect(within(centre).getByText(teamViewEmpty.page.title)).toBeVisible();
  expect(within(right).getByText(teamViewEmpty.chat.title)).toBeVisible();
});

test("the inbox starts with the right slot closed", async () => {
  await openTeam("/");

  expect(screen.getByRole("region", { name: "Left slot" })).toBeVisible();
  expect(screen.queryByRole("region", { name: "Right slot" })).toBeNull();
});

test("a side slot toggles closed and open from the top bar", async () => {
  const user = userEvent.setup();
  await openTeam();
  const toggle = screen.getByRole("button", { name: "Right slot" });
  expect(toggle).toHaveAttribute("aria-expanded", "true");

  await user.click(toggle);

  expect(toggle).toHaveAttribute("aria-expanded", "false");
  expect(screen.queryByRole("region", { name: "Right slot" })).toBeNull();
  await user.click(toggle);
  expect(screen.getByRole("region", { name: "Right slot" })).toBeVisible();
});

test("the centre slot cannot be closed", async () => {
  await openTeam();

  expect(screen.queryByRole("button", { name: "Centre slot" })).toBeNull();
  expect(screen.getByRole("region", { name: "Centre slot" })).toBeVisible();
});

test("a quick close is kept in this browser, so a reload keeps it", async () => {
  const user = userEvent.setup();
  const first = await openTeam();
  await user.click(screen.getByRole("button", { name: "Left slot" }));
  expect(first).toBeVisible();
  expect(stored()).toMatchObject({ open: { left: false } });

  document.body.replaceChildren();
  await openTeam();

  expect(screen.queryByRole("region", { name: "Left slot" })).toBeNull();
  expect(screen.getByRole("region", { name: "Right slot" })).toBeVisible();
});

// The Chat tab

test("the Chat tab is hidden while the chat slot is open, and returns when it closes", async () => {
  const user = userEvent.setup();
  await openTeam();
  const tabs = await screen.findByRole("navigation", { name: "Team views" });
  expect(within(tabs).queryByRole("link", { name: "Chat" })).toBeNull();

  await user.click(screen.getByRole("button", { name: "Right slot" }));

  expect(within(tabs).getByRole("link", { name: "Chat" })).toBeVisible();
});

test("opening the Chat tab's address with the chat slot open lands on Runs", async () => {
  await openTeam("/teams/Research/chat");

  expect(
    await screen.findByRole("link", { name: "Runs", current: "page" }),
  ).toBeVisible();
});

test("on a phone the Chat tab is always there", async () => {
  setViewport(phone);
  signIn();
  openApp("/teams/Research/page");

  const tabs = await screen.findByRole("navigation", { name: "Team views" });
  expect(within(tabs).getByRole("link", { name: "Chat" })).toBeVisible();
});

// Rearranging

test("any view can go in any slot", async () => {
  const user = userEvent.setup();
  const centre = await openTeam();

  await user.selectOptions(
    screen.getByRole("combobox", { name: "View in left slot" }),
    "Runs",
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "View in right slot" }),
    "Teams",
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "View in centre slot" }),
    "Inbox",
  );

  const left = screen.getByRole("region", { name: "Left slot" });
  const right = screen.getByRole("region", { name: "Right slot" });
  expect(await within(left).findByText("Succeeded")).toBeVisible();
  expect(within(right).getByRole("link", { name: "Writing" })).toBeVisible();
  expect(
    within(centre).getByRole("heading", { level: 1, name: "Inbox" }),
  ).toBeVisible();
});

test("a Run transcript in a slot shows the Run the address is on", async () => {
  const user = userEvent.setup();
  await openTeam("/teams/Research/runs/run-1");

  await user.selectOptions(
    screen.getByRole("combobox", { name: "View in left slot" }),
    "Run transcript",
  );

  const left = screen.getByRole("region", { name: "Left slot" });
  expect(await within(left).findByText(/Check the reading list/)).toBeVisible();
});

test("a Run transcript with no Run open says so", async () => {
  const user = userEvent.setup();
  await openTeam();

  await user.selectOptions(
    screen.getByRole("combobox", { name: "View in right slot" }),
    "Run transcript",
  );

  expect(
    within(screen.getByRole("region", { name: "Right slot" })).getByText(
      runTranscriptEmpty.title,
    ),
  ).toBeVisible();
});

test("a rearrangement lasts for the session, and a reload restores the Team's default", async () => {
  const user = userEvent.setup();
  await openTeam();
  await user.selectOptions(
    screen.getByRole("combobox", { name: "View in right slot" }),
    "Lists",
  );
  // Another Team has its own Layout, and coming back finds this one as it was left.
  await user.click(await screen.findByRole("link", { name: "Writing" }));
  expect(
    within(await screen.findByRole("region", { name: "Right slot" })).getByText(
      teamViewEmpty.chat.title,
    ),
  ).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Research" }));
  expect(
    within(screen.getByRole("region", { name: "Right slot" })).getByText(
      teamViewEmpty.lists.title,
    ),
  ).toBeVisible();

  document.body.replaceChildren();
  await openTeam();

  expect(
    within(screen.getByRole("region", { name: "Right slot" })).getByText(
      teamViewEmpty.chat.title,
    ),
  ).toBeVisible();
});

test("a rearrangement is not kept in the browser's storage", async () => {
  const user = userEvent.setup();
  await openTeam();

  await user.selectOptions(
    screen.getByRole("combobox", { name: "View in right slot" }),
    "Lists",
  );

  expect(localStorage.getItem(slotPrefsKey)).toBeNull();
});

// The chat outside a Team

test("outside a Team the chat slot shows the last Team chatted with, and a switcher changes it", async () => {
  const user = userEvent.setup();
  await openTeam("/teams/Writing/page");
  await user.click(await screen.findByRole("link", { name: "Inbox" }));

  await user.click(screen.getByRole("button", { name: "Right slot" }));

  const right = await screen.findByRole("region", { name: "Right slot" });
  expect(within(right).getByText(teamViewEmpty.chat.title)).toBeVisible();
  const switcher = screen.getByRole("combobox", { name: "Team" });
  expect(switcher).toHaveValue("Writing");
  await user.selectOptions(switcher, "Planning");
  expect(switcher).toHaveValue("Planning");
});

test("inside a Team there is no Team switcher", async () => {
  await openTeam();

  expect(screen.queryByRole("combobox", { name: "Team" })).toBeNull();
});

// The dividers

test("a divider moves with the arrow keys, between a smallest and a largest width", async () => {
  const user = userEvent.setup();
  await openTeam();
  const divider = screen.getByRole("separator", { name: "Resize left slot" });
  expect(divider).toHaveAttribute("aria-valuenow", "240");

  divider.focus();
  await user.keyboard("{ArrowRight}");
  expect(divider).toHaveAttribute("aria-valuenow", "256");
  await user.keyboard("{ArrowLeft}{ArrowLeft}");
  expect(divider).toHaveAttribute("aria-valuenow", "224");
  await user.keyboard("{End}");
  expect(divider).toHaveAttribute("aria-valuenow", "320");
  await user.keyboard("{ArrowRight}");
  expect(divider).toHaveAttribute("aria-valuenow", "320");
  await user.keyboard("{Home}");
  expect(divider).toHaveAttribute("aria-valuenow", "200");
  await user.keyboard("{ArrowLeft}");
  expect(divider).toHaveAttribute("aria-valuenow", "200");
});

test("the right divider grows its slot as it moves left", async () => {
  const user = userEvent.setup();
  await openTeam();
  const divider = screen.getByRole("separator", { name: "Resize right slot" });
  expect(divider).toHaveAttribute("aria-valuenow", "380");

  divider.focus();
  await user.keyboard("{ArrowLeft}");

  expect(divider).toHaveAttribute("aria-valuenow", "396");
  expect(divider).toHaveAttribute("aria-valuemin", "320");
  expect(divider).toHaveAttribute("aria-valuemax", "520");
});

test("a divider is dragged with the pointer", async () => {
  const user = userEvent.setup();
  await openTeam();
  const divider = screen.getByRole("separator", { name: "Resize left slot" });

  await user.pointer([
    { keys: "[MouseLeft>]", target: divider, coords: { clientX: 240 } },
    { coords: { clientX: 280 } },
    { keys: "[/MouseLeft]" },
  ]);

  expect(divider).toHaveAttribute("aria-valuenow", "280");
});

test("widths are kept in this browser and are there after a reload", async () => {
  const user = userEvent.setup();
  await openTeam();
  screen.getByRole("separator", { name: "Resize left slot" }).focus();
  await user.keyboard("{ArrowRight}");
  expect(stored()).toMatchObject({ width: { left: 256 } });

  document.body.replaceChildren();
  await openTeam();

  expect(
    screen.getByRole("separator", { name: "Resize left slot" }),
  ).toHaveAttribute("aria-valuenow", "256");
});

test("a width saved out of range, or unreadable, is brought back in range", async () => {
  localStorage.setItem(
    slotPrefsKey,
    JSON.stringify({ width: { left: 9000, right: "wide" } }),
  );

  await openTeam();

  expect(
    screen.getByRole("separator", { name: "Resize left slot" }),
  ).toHaveAttribute("aria-valuenow", "320");
  expect(
    screen.getByRole("separator", { name: "Resize right slot" }),
  ).toHaveAttribute("aria-valuenow", "380");
});

test("storage that holds nonsense is ignored", async () => {
  localStorage.setItem(slotPrefsKey, "{not json");

  await openTeam();

  expect(screen.getByRole("region", { name: "Left slot" })).toBeVisible();
});

// 768 to 1279px

test("on a narrow laptop the centre has one side slot, and the other opens over it", async () => {
  const user = userEvent.setup();
  await openTeam("/teams/Research/page", narrowLaptop);
  expect(screen.getByRole("region", { name: "Left slot" })).toBeVisible();
  expect(screen.queryByRole("region", { name: "Right slot" })).toBeNull();

  await user.click(screen.getByRole("button", { name: "Right slot" }));

  const overlay = screen.getByRole("dialog", { name: "Right slot" });
  expect(within(overlay).getByText(teamViewEmpty.chat.title)).toBeVisible();
  // The slot beside the centre stays where it was.
  expect(screen.getByRole("region", { name: "Left slot" })).toBeVisible();
});

test("an overlay closes on Escape, on its close button and on its toggle", async () => {
  const user = userEvent.setup();
  await openTeam("/teams/Research/page", narrowLaptop);
  const toggle = screen.getByRole("button", { name: "Right slot" });

  await user.click(toggle);
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();

  await user.click(toggle);
  await user.click(screen.getByRole("button", { name: "Close right slot" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(toggle).toHaveAttribute("aria-expanded", "false");
});

test("Tab and Shift+Tab stay inside an open overlay", async () => {
  const user = userEvent.setup();
  await openTeam("/teams/Research/page", narrowLaptop);
  await user.click(screen.getByRole("button", { name: "Right slot" }));
  const overlay = screen.getByRole("dialog", { name: "Right slot" });

  for (let press = 0; press < 12; press += 1) {
    await user.tab();
    expect(overlay).toContainElement(document.activeElement as HTMLElement);
  }
  for (let press = 0; press < 12; press += 1) {
    await user.tab({ shift: true });
    expect(overlay).toContainElement(document.activeElement as HTMLElement);
  }
});

test("Escape closes the overlay and gives the focus back to the control that opened it", async () => {
  const user = userEvent.setup();
  await openTeam("/teams/Research/page", narrowLaptop);
  const toggle = screen.getByRole("button", { name: "Right slot" });
  await user.click(toggle);
  await user.tab();

  await user.keyboard("{Escape}");

  expect(screen.queryByRole("dialog")).toBeNull();
  expect(toggle).toHaveFocus();
});

test("a side slot is held back so the centre keeps its room", async () => {
  const user = userEvent.setup();
  localStorage.setItem(
    slotPrefsKey,
    JSON.stringify({ width: { right: 520 }, open: { left: false } }),
  );
  await openTeam("/teams/Research/page", 800);

  const divider = screen.getByRole("separator", { name: "Resize right slot" });

  // 800px, less the 400px the centre keeps and the 12px divider.
  expect(divider).toHaveAttribute("aria-valuenow", "388");
  expect(divider).toHaveAttribute("aria-valuemax", "388");
  divider.focus();
  await user.keyboard("{ArrowLeft}{ArrowLeft}");
  expect(divider).toHaveAttribute("aria-valuenow", "388");
  await user.keyboard("{ArrowRight}");
  expect(divider).toHaveAttribute("aria-valuenow", "372");
});

test("an overlay is not a quick close: nothing is kept in the browser", async () => {
  const user = userEvent.setup();
  await openTeam("/teams/Research/page", narrowLaptop);

  await user.click(screen.getByRole("button", { name: "Right slot" }));
  await user.keyboard("{Escape}");

  expect(localStorage.getItem(slotPrefsKey)).toBeNull();
});

test("on a narrow laptop the Chat tab stays while the chat slot is not on screen", async () => {
  await openTeam("/teams/Research/page", narrowLaptop);

  const tabs = await screen.findByRole("navigation", { name: "Team views" });
  expect(within(tabs).getByRole("link", { name: "Chat" })).toBeVisible();
});

test("closing the docked slot lets the other dock", async () => {
  const user = userEvent.setup();
  await openTeam("/teams/Research/page", narrowLaptop);

  await user.click(screen.getByRole("button", { name: "Left slot" }));

  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.queryByRole("region", { name: "Left slot" })).toBeNull();
  expect(screen.getByRole("region", { name: "Right slot" })).toBeVisible();
});

// Under 768px

test("under 768px nothing changes: one column, no slots, no dividers", async () => {
  setViewport(phone);
  signIn();
  openApp("/teams/Research/page");

  expect(
    await screen.findByRole("heading", { level: 1, name: "Research" }),
  ).toBeVisible();
  expect(screen.queryByRole("separator")).toBeNull();
  expect(screen.queryByRole("region", { name: /slot/ })).toBeNull();
  expect(screen.queryByRole("button", { name: /slot/ })).toBeNull();
  expect(screen.getByRole("button", { name: "Teams" })).toBeVisible();
});
