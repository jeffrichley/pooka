import { AxeBuilder } from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { hostileHost } from "../src/gallery/fixtures/blocks";
import { gallerySectionIds, galleryWidths } from "../src/gallery/section-ids";

// The browser check (#106): every gallery section, at phone and laptop width, in both
// modes. It fails on a console error, a sideways-scrolling document, or a serious or
// critical accessibility violation. It compares no pixels.

const schemes = ["light", "dark"] as const;

/** The gallery is behind sign-in, so the browser is told who is signed in. */
async function signIn(page: Page) {
  await page.route("**/api/me", (route) =>
    route.fulfill({
      json: { id: "p1", workspace_id: "w1", subject: "person@example.test" },
    }),
  );
}

/** The gallery draws its sections in a frame of the preview width: the frame's own page. */
async function previewFrame(page: Page) {
  const frame = await (
    await page.locator("iframe").elementHandle()
  ).contentFrame();
  if (frame === null) throw new Error("no preview frame");
  return frame;
}

/** Neither the gallery's page nor the preview's page may scroll sideways. */
async function expectNoSidewaysScroll(page: Page) {
  const frame = await previewFrame(page);
  for (const where of [page, frame]) {
    const overflow = await where.evaluate(() => {
      const root = document.documentElement;
      return root.scrollWidth - root.clientWidth;
    });
    expect(overflow, "the document scrolls sideways").toBeLessThanOrEqual(0);
  }
}

for (const viewport of galleryWidths) {
  for (const scheme of schemes) {
    test(`the gallery at ${String(viewport)}px in ${scheme} mode`, async ({
      page,
    }) => {
      const problems: string[] = [];
      page.on("console", (message) => {
        if (message.type() === "error") problems.push(message.text());
      });
      page.on("pageerror", (error) => problems.push(error.message));

      await signIn(page);
      await page.setViewportSize({ width: viewport, height: 800 });
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto("/gallery");
      await expect(
        page.getByRole("heading", { level: 1, name: "Gallery" }),
      ).toBeVisible();

      for (const previewWidth of galleryWidths) {
        await page
          .getByRole("button", {
            name: `${String(previewWidth)}px`,
            exact: true,
          })
          .click();

        const preview = page.frameLocator("iframe");
        await expect(
          preview.getByRole("heading", { level: 1, name: "Gallery preview" }),
        ).toBeAttached();

        for (const id of gallerySectionIds) {
          const section = preview.locator(`section#${id}`);
          await section.scrollIntoViewIfNeeded();
          await expect(section).toBeVisible();
          await expectNoSidewaysScroll(page);
        }

        // The whole page, which axe walks into the preview frame: every section in it.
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
          `accessibility violations at preview ${String(previewWidth)}px`,
        ).toEqual([]);
      }

      expect(problems, "console errors").toEqual([]);
    });
  }
}

test("the preview is its own viewport, so breakpoints follow its width", async ({
  page,
}) => {
  await signIn(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/gallery");
  const asksForLaptop = () =>
    previewFrame(page).then((frame) =>
      frame.evaluate(() => globalThis.matchMedia("(min-width: 768px)").matches),
    );

  await page.getByRole("button", { name: "390px", exact: true }).click();
  await expect
    .poll(asksForLaptop, "a 390px preview in a 1280px window")
    .toBe(false);

  await page.getByRole("button", { name: "1280px", exact: true }).click();
  await expect.poll(asksForLaptop, "a 1280px preview").toBe(true);
});

test("the hostile fixture runs nothing and fetches nothing from outside", async ({
  page,
}) => {
  const outside: string[] = [];
  const dialogs: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).hostname === hostileHost)
      outside.push(request.url());
  });
  page.on("dialog", (dialog) => {
    dialogs.push(dialog.message());
    void dialog.dismiss();
  });

  await signIn(page);
  await page.goto("/gallery");
  const section = page.frameLocator("iframe").locator("section#hostile-block");
  await section.scrollIntoViewIfNeeded();
  await expect(section.getByText("Click for a prize")).toBeVisible();
  // Let any image or script the page wrongly started have time to be requested.
  await page.waitForLoadState("networkidle");

  expect(outside, "requests to the outside").toEqual([]);
  expect(dialogs, "scripts that ran").toEqual([]);
  expect(await (await previewFrame(page)).title()).not.toBe("hacked");
  await expect(section.locator("img, script")).toHaveCount(0);
  await expect(
    section.getByRole("link", { name: "Click for a prize" }),
  ).toHaveCount(0);
});
