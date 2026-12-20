import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";
import { Gallery } from "./Gallery";
import { emptyStates, loadingLabel } from "./fixtures/states";
import { slotFixtures } from "./fixtures/slots";
import { teamChips } from "./fixtures/teams";
import { gallerySectionIds } from "./section-ids";

function openGallery(address = "/gallery") {
  render(
    <MemoryRouter initialEntries={[address]}>
      <Gallery />
    </MemoryRouter>,
  );
}

/** What the preview frame shows: the sections alone. */
const inFrame = "/gallery?frame";

test("the gallery has a section for each id the browser check visits", () => {
  openGallery(inFrame);

  const found = screen
    .getAllByRole("region")
    .filter((region) => gallerySectionIds.some((id) => region.id === id))
    .map((region) => region.id);

  expect(found).toEqual([...gallerySectionIds]);
});

test("every fixture appears in the gallery", () => {
  openGallery(inFrame);

  for (const fixture of emptyStates) {
    expect(screen.getAllByText(fixture.title)[0]).toBeVisible();
  }
  for (const team of teamChips) {
    expect(screen.getAllByText(team.name)[0]).toBeVisible();
  }
  expect(screen.getByRole("status", { name: loadingLabel })).toBeVisible();
  expect(
    screen.getAllByRole("heading", { name: /signed out/i }).length,
  ).toBeGreaterThan(0);
});

test("each Block kind shows typical, empty and overflow, and the unknown kind its card", () => {
  openGallery(inFrame);

  for (const title of [
    "Markdown Block",
    "Key-value Block",
    "Link Block",
    "Table Block",
    "Diff Block",
    "Image Block",
    "Buttons Block",
  ]) {
    const section = screen.getByRole("region", { name: title });
    for (const state of ["typical", "empty", "overflow"]) {
      expect(section).toHaveTextContent(state);
    }
  }
  expect(
    screen.getByRole("region", { name: /unknown kind/i }),
  ).toHaveTextContent("Can't show this here");
});

test("the image shows its broken state, and the buttons their disabled and pending states", () => {
  openGallery(inFrame);

  expect(screen.getByRole("region", { name: "Image Block" })).toHaveTextContent(
    "broken",
  );
  const buttons = screen.getByRole("region", { name: "Buttons Block" });
  expect(buttons).toHaveTextContent("disabled");
  expect(buttons).toHaveTextContent("pending");
  expect(within(buttons).getAllByRole("button", { busy: true })).toHaveLength(
    1,
  );
});

test("every arrangement of the slots is shown, with the slots it says are open", () => {
  openGallery(inFrame);

  for (const fixture of slotFixtures) {
    const stage = screen.getByRole("region", { name: fixture.name });
    for (const side of ["left", "right"] as const) {
      const shown =
        fixture.visible.docked.includes(side) ||
        fixture.visible.overlay === side;
      const name = side === "left" ? "Left slot" : "Right slot";
      expect(within(stage).queryByRole("region", { name }) !== null).toBe(
        shown,
      );
    }
  }
});

test("the hostile fixture shows nothing that runs or loads", () => {
  openGallery(inFrame);

  const section = screen.getByRole("region", { name: /hostile/i });
  expect(section.querySelector("script, img")).toBeNull();
  expect(section).toHaveTextContent("Click for a prize");
  expect(screen.queryByRole("link", { name: "Click for a prize" })).toBeNull();
});

test("the width toggle picks 390px or 1280px", async () => {
  const user = userEvent.setup();
  openGallery();
  const phone = screen.getByRole("button", { name: "390px" });
  const laptop = screen.getByRole("button", { name: "1280px" });

  await user.click(laptop);

  expect(laptop).toHaveAttribute("aria-pressed", "true");
  expect(phone).toHaveAttribute("aria-pressed", "false");

  await user.click(phone);

  expect(phone).toHaveAttribute("aria-pressed", "true");
});

test("the preview is a frame of the chosen width, so breakpoints follow it", async () => {
  const user = userEvent.setup();
  openGallery();

  await user.click(screen.getByRole("button", { name: "390px" }));
  const phone = screen.getByTitle("Preview at 390px");

  expect(phone).toHaveAttribute("width", "390");
  expect(phone).toHaveAttribute("src", "/gallery?frame");

  await user.click(screen.getByRole("button", { name: "1280px" }));

  expect(screen.getByTitle("Preview at 1280px")).toHaveAttribute(
    "width",
    "1280",
  );
});

test("the gallery has no theme switch: it follows the OS", () => {
  openGallery();

  expect(
    screen.queryByRole("button", { name: /dark|light|theme/i }),
  ).toBeNull();
});
