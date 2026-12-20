import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";
import { Gallery } from "./Gallery";
import { emptyStates, loadingLabel } from "./fixtures/states";
import { teamChips } from "./fixtures/teams";
import { gallerySectionIds } from "./section-ids";

function openGallery() {
  render(
    <MemoryRouter>
      <Gallery />
    </MemoryRouter>,
  );
}

test("the gallery has a section for each id the browser check visits", () => {
  openGallery();

  const found = screen
    .getAllByRole("region")
    .filter((region) => gallerySectionIds.some((id) => region.id === id))
    .map((region) => region.id);

  expect(found).toEqual([...gallerySectionIds]);
});

test("every fixture appears in the gallery", () => {
  openGallery();

  for (const fixture of emptyStates) {
    expect(screen.getByText(fixture.title)).toBeVisible();
  }
  for (const team of teamChips) {
    expect(screen.getByText(team.name)).toBeVisible();
  }
  expect(screen.getByRole("status", { name: loadingLabel })).toBeVisible();
  expect(
    screen.getAllByRole("heading", { name: /signed out/i }).length,
  ).toBeGreaterThan(0);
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

test("the gallery has no theme switch: it follows the OS", () => {
  openGallery();

  expect(
    screen.queryByRole("button", { name: /dark|light|theme/i }),
  ).toBeNull();
});
