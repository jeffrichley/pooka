import { AxeBuilder } from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { shellPerson, shellTeams } from "../src/gallery/fixtures/shell";

// The three slots in a real browser: the dividers, what is kept in the browser, and the
// narrow-laptop overlay. It compares no pixels.

const laptop = { width: 1280, height: 800 };
const narrow = { width: 1000, height: 800 };
const phone = { width: 390, height: 800 };

async function signIn(page: Page) {
  await page.route("**/api/me", (route) =>
    route.fulfill({ json: shellPerson }),
  );
  await page.route("**/api/teams", (route) =>
    route.fulfill({ json: shellTeams }),
  );
}

async function sidewaysOverflow(page: Page) {
  return page.evaluate(() => {
    const root = document.documentElement;
    return root.scrollWidth - root.clientWidth;
  });
}

async function widthOf(page: Page, name: string) {
  const box = await page.getByRole("region", { name }).boundingBox();
  if (box === null) throw new Error(`no ${name}`);
  return Math.round(box.width);
}

test("from 1280px a Team shows three slots, and dragging a divider resizes its slot within limits", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize(laptop);
  await page.goto("/teams/Research/page");
  await expect(page.getByRole("region", { name: "Right slot" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Left slot" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Centre slot" })).toBeVisible();
  expect(await widthOf(page, "Left slot")).toBe(240);

  const divider = page.getByRole("separator", { name: "Resize left slot" });
  const box = await divider.boundingBox();
  if (box === null) throw new Error("no divider");
  const x = box.x + box.width / 2;
  const y = box.y + box.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 50, y, { steps: 5 });
  await page.mouse.up();
  expect(await widthOf(page, "Left slot")).toBe(290);

  // Dragged far past the largest width, it stops there.
  const moved = await divider.boundingBox();
  if (moved === null) throw new Error("no divider");
  await page.mouse.move(moved.x + 5, y);
  await page.mouse.down();
  await page.mouse.move(moved.x + 400, y, { steps: 5 });
  await page.mouse.up();
  expect(await widthOf(page, "Left slot")).toBe(320);
  expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
});

test("a divider answers the keyboard, and the width is still there after a reload", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize(laptop);
  await page.goto("/teams/Research/page");
  const divider = page.getByRole("separator", { name: "Resize right slot" });

  await divider.focus();
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft");
  expect(await widthOf(page, "Right slot")).toBe(412);

  await page.reload();
  await expect(page.getByRole("region", { name: "Right slot" })).toBeVisible();
  expect(await widthOf(page, "Right slot")).toBe(412);
});

test("a quick close survives a reload, and is not part of the Layout", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize(laptop);
  await page.goto("/teams/Research/page");

  await page.getByRole("button", { name: "Right slot" }).click();
  await expect(page.getByRole("region", { name: "Right slot" })).toBeHidden();
  await page.reload();

  await expect(page.getByRole("region", { name: "Left slot" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Right slot" })).toBeHidden();
  const kept = await page.evaluate(() => localStorage.getItem("pooka.slots"));
  expect(JSON.parse(kept ?? "null")).toMatchObject({ open: { right: false } });
});

test("a rearrangement lasts for the session, and a reload restores the default", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize(laptop);
  await page.goto("/teams/Research/page");

  await page
    .getByRole("combobox", { name: "View in right slot" })
    .selectOption("Lists");
  await expect(
    page.getByRole("region", { name: "Right slot" }).getByText("No Lists yet"),
  ).toBeVisible();

  await page.reload();

  await expect(
    page
      .getByRole("region", { name: "Right slot" })
      .getByText("No messages yet"),
  ).toBeVisible();
});

test("the Chat tab gives way while the chat slot is open", async ({ page }) => {
  await signIn(page);
  await page.setViewportSize(laptop);
  await page.goto("/teams/Research/page");
  const tabs = page.getByRole("navigation", { name: "Team views" });
  await expect(tabs.getByRole("link", { name: "Runs" })).toBeVisible();
  await expect(tabs.getByRole("link", { name: "Chat" })).toBeHidden();

  await page.getByRole("button", { name: "Right slot" }).click();

  await expect(tabs.getByRole("link", { name: "Chat" })).toBeVisible();
});

test("every slot arrangement passes the accessibility check at laptop width", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize(laptop);
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    for (const path of ["/", "/teams/Research/runs"]) {
      await page.goto(path);
      await expect(
        page.getByRole("region", { name: "Centre slot" }),
      ).toBeVisible();
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(
        violations
          .filter((v) => v.impact === "serious" || v.impact === "critical")
          .map((v) => ({ rule: v.id, nodes: v.nodes.map((n) => n.target) })),
        `${path} in ${scheme} mode`,
      ).toEqual([]);
    }
  }
});

test("from 768 to 1279px the centre has one side slot, and the other opens over it", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize(narrow);
  await page.goto("/teams/Research/page");
  await expect(page.getByRole("region", { name: "Left slot" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Right slot" })).toBeHidden();
  const centreBefore = await widthOf(page, "Centre slot");

  await page.getByRole("button", { name: "Right slot" }).click();

  const overlay = page.getByRole("dialog", { name: "Right slot" });
  await expect(overlay).toBeVisible();
  // It sits over the centre, so the centre keeps its width.
  expect(await widthOf(page, "Centre slot")).toBe(centreBefore);
  expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(
    violations.filter((v) => v.impact === "serious" || v.impact === "critical"),
  ).toEqual([]);

  await page.keyboard.press("Escape");
  await expect(overlay).toBeHidden();
});

test("under 768px nothing changes: no slots, no dividers", async ({ page }) => {
  await signIn(page);
  await page.setViewportSize(phone);
  await page.goto("/teams/Research/page");

  await expect(
    page.getByRole("heading", { level: 1, name: "Research" }),
  ).toBeVisible();
  await expect(page.getByRole("separator")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Right slot" })).toHaveCount(0);
  await expect(
    page
      .getByRole("navigation", { name: "Team views" })
      .getByRole("link", { name: "Chat" }),
  ).toBeVisible();
});
