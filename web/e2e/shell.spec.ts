import { AxeBuilder } from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import {
  everyRun,
  runsByOutcome,
  transcriptEvents,
} from "../src/gallery/fixtures/runs";
import { shellPerson, shellTeams } from "../src/gallery/fixtures/shell";

// The app shell in a real browser, at phone and laptop width: where the Teams list sits,
// the tap targets, the tab bar, and the same sideways-scroll and accessibility checks as
// the gallery. It compares no pixels.

const phone = { width: 390, height: 800 };
const laptop = { width: 1280, height: 800 };
const schemes = ["light", "dark"] as const;

const screens = [
  "/",
  "/teams/Research/page",
  "/teams/Research/chat",
  "/teams/Research/lists",
  "/teams/Research/runs",
  "/teams/Research/runs/run-1",
  "/teams/Research/changelog",
  "/teams/Research/settings",
  "/teams/Research/settings/general",
  "/teams/Research/settings/tool-packs",
  "/secrets",
  "/new-team",
  "/settings",
  "/settings/general",
  "/settings/connections",
];

async function signIn(page: Page) {
  await page.route("**/api/me", (route) =>
    route.fulfill({ json: shellPerson }),
  );
  await page.route("**/api/teams", (route) =>
    route.fulfill({ json: shellTeams }),
  );
  await page.route("**/api/teams/*/runs", (route) =>
    route.fulfill({ json: everyRun }),
  );
  await page.route("**/api/runs/*", (route) =>
    route.fulfill({ json: runsByOutcome.succeeded }),
  );
  await page.route("**/api/runs/*/transcript", (route) =>
    route.fulfill({ json: transcriptEvents }),
  );
}

async function sidewaysOverflow(page: Page) {
  return page.evaluate(() => {
    const root = document.documentElement;
    return root.scrollWidth - root.clientWidth;
  });
}

for (const scheme of schemes) {
  for (const [label, size] of [
    ["phone", phone],
    ["laptop", laptop],
  ] as const) {
    test(`every screen at ${label} width in ${scheme} mode: no console error, no sideways scroll, no serious violation`, async ({
      page,
    }) => {
      const problems: string[] = [];
      page.on("console", (message) => {
        if (message.type() === "error") problems.push(message.text());
      });
      page.on("pageerror", (error) => problems.push(error.message));
      await signIn(page);
      await page.setViewportSize(size);
      await page.emulateMedia({ colorScheme: scheme });

      for (const path of screens) {
        await page.goto(path);
        await expect(
          page.getByRole("heading", { level: 1 }).first(),
        ).toBeVisible();

        expect(
          await sidewaysOverflow(page),
          `${path} scrolls sideways`,
        ).toBeLessThanOrEqual(0);
        const { violations } = await new AxeBuilder({ page }).analyze();
        expect(
          violations
            .filter(
              (violation) =>
                violation.impact === "serious" ||
                violation.impact === "critical",
            )
            .map((violation) => ({
              rule: violation.id,
              nodes: violation.nodes.map((node) => node.target),
            })),
          `accessibility violations on ${path}`,
        ).toEqual([]);
      }

      expect(problems, "console errors").toEqual([]);
    });
  }
}

test("from 768px the Teams list is a sidebar, and there is no menu button", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize({ width: 768, height: 800 });
  await page.goto("/");

  await expect(
    page.getByRole("navigation", { name: "Workspace" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Teams" })).toBeHidden();
});

test("under 768px the Teams list is a drawer behind the menu button", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize({ width: 767, height: 800 });
  await page.goto("/");

  await expect(
    page.getByRole("navigation", { name: "Workspace" }),
  ).toBeHidden();
  await page.getByRole("button", { name: "Teams" }).click();
  const drawer = page.getByRole("dialog", { name: "Teams" });
  await expect(drawer).toBeVisible();

  await drawer.getByRole("link", { name: "Writing" }).click();

  await expect(drawer).toBeHidden();
  await expect(
    page.getByRole("heading", { level: 1, name: "Writing" }),
  ).toBeVisible();
});

test("on a phone every tap target is at least 44px tall", async ({ page }) => {
  await signIn(page);
  await page.setViewportSize(phone);

  for (const path of ["/", "/teams/Research/page", "/settings"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
    await page.getByRole("button", { name: "Teams" }).click();
    const sizes = await page
      .locator("a:visible, button:visible")
      .evaluateAll((targets) =>
        targets
          .filter((target) => target.getAttribute("aria-hidden") !== "true")
          .map((target) => ({
            name: target.textContent.trim() || target.ariaLabel,
            height: target.getBoundingClientRect().height,
          })),
      );
    const short = sizes.filter((target) => target.height < 44);
    expect(short, `tap targets under 44px on ${path}`).toEqual([]);
  }
});

test("on a phone a Team's tab bar scrolls sideways inside itself", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize(phone);
  await page.goto("/teams/Research/page");

  const bar = page
    .getByRole("navigation", { name: "Team views" })
    .locator("ul");
  const [scrollWidth, clientWidth] = await bar.evaluate((list) => [
    list.scrollWidth,
    list.clientWidth,
  ]);

  expect(scrollWidth).toBeGreaterThan(clientWidth);
  expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
});

test("the open tab is brought into the phone tab bar", async ({ page }) => {
  await signIn(page);
  await page.setViewportSize(phone);
  await page.goto("/teams/Research/settings");

  const bar = page
    .getByRole("navigation", { name: "Team views" })
    .locator("ul");

  await expect(
    page.getByRole("link", { name: "Settings", exact: true }),
  ).toBeInViewport();
  expect(await bar.evaluate((list) => list.scrollLeft)).toBeGreaterThan(0);
});

test("the safe-area utilities and viewport-fit are in place", async ({
  page,
}) => {
  await signIn(page);
  await page.goto("/");

  const viewport = await page
    .locator('meta[name="viewport"]')
    .getAttribute("content");
  expect(viewport).toContain("viewport-fit=cover");
  const header = page.locator("header").first();
  // No inset in this window, so the padding is 0 rather than a missing rule.
  await expect(header).toHaveCSS("padding-top", "0px");
});

test("a phone's settings list is its own screen, and a section opens over it", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize(phone);
  await page.goto("/settings");

  const list = page.getByRole("navigation", {
    name: "Workspace settings sections",
  });
  await expect(list).toBeVisible();
  await expect(page.getByRole("heading", { name: "General" })).toBeHidden();

  await list.getByRole("link", { name: "Connections" }).click();

  await expect(list).toBeHidden();
  await expect(
    page.getByRole("heading", { level: 2, name: "Connections" }),
  ).toBeVisible();
});

test("from 768px settings show the list and a section side by side", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize(laptop);
  await page.goto("/settings");

  await expect(
    page.getByRole("navigation", { name: "Workspace settings sections" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { level: 2, name: "General" }),
  ).toBeVisible();
});
