import { AxeBuilder } from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { gallerySectionIds } from "../src/gallery/section-ids";

// The browser check (#106): every gallery section, at phone and laptop width, in both
// modes. It fails on a console error, a sideways-scrolling document, or a serious or
// critical accessibility violation. It compares no pixels.

const viewports = [390, 1280] as const;
const schemes = ["light", "dark"] as const;
const previewWidths = [390, 1280] as const;

/** The gallery is behind sign-in, so the browser is told who is signed in. */
async function signIn(page: Page) {
  await page.route("**/api/me", (route) =>
    route.fulfill({
      json: { id: "p1", workspace_id: "w1", subject: "person@example.test" },
    }),
  );
}

async function expectNoSidewaysScroll(page: Page) {
  const overflow = await page.evaluate(() => {
    const root = document.documentElement;
    return root.scrollWidth - root.clientWidth;
  });
  expect(overflow, "the document scrolls sideways").toBeLessThanOrEqual(0);
}

for (const viewport of viewports) {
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

      for (const previewWidth of previewWidths) {
        await page
          .getByRole("button", {
            name: `${String(previewWidth)}px`,
            exact: true,
          })
          .click();

        for (const id of gallerySectionIds) {
          const section = page.locator(`section#${id}`);
          await section.scrollIntoViewIfNeeded();
          await expect(section).toBeVisible();
          await expectNoSidewaysScroll(page);

          const { violations } = await new AxeBuilder({ page })
            .include(`section#${id}`)
            .analyze();
          const serious = violations.filter(
            (violation) =>
              violation.impact === "serious" || violation.impact === "critical",
          );
          expect(
            serious.map((violation) => ({
              rule: violation.id,
              impact: violation.impact,
              nodes: violation.nodes.map((node) => node.target),
            })),
            `accessibility violations in ${id} at preview ${String(previewWidth)}px`,
          ).toEqual([]);
        }

        // The page around the sections: the header, the toggle, the preview frame.
        const { violations } = await new AxeBuilder({ page }).analyze();
        expect(
          violations
            .filter(
              (violation) =>
                violation.impact === "serious" ||
                violation.impact === "critical",
            )
            .map((violation) => violation.id),
          `accessibility violations on the page at preview ${String(previewWidth)}px`,
        ).toEqual([]);
      }

      expect(problems, "console errors").toEqual([]);
    });
  }
}
