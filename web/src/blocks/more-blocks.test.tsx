import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import {
  brokenImage,
  buttonsFixtures,
  buttonsWithDestructive,
  diffFixtures,
  imageFixtures,
  tableFixtures,
} from "@/gallery/fixtures/blocks";
import { BlockView, type AnyBlock } from "./blocks";
import { parseDiff } from "./parse-diff";

function draw(
  block: AnyBlock,
  buttons?: Parameters<typeof BlockView>[0]["buttons"],
) {
  return render(<BlockView block={block} {...(buttons && { buttons })} />);
}

/** The block of the fixture at an index: the gallery lists typical, empty, overflow. */
function pick(
  fixtures: readonly { block: AnyBlock }[],
  index: number,
): AnyBlock {
  const fixture = fixtures[index];
  if (fixture === undefined) throw new Error("no such fixture");
  return fixture.block;
}

// --- table -------------------------------------------------------------------------

test("a table shows its caption, headers and every cell", () => {
  draw(pick(tableFixtures, 0));

  expect(screen.getByRole("table", { name: "Words per page" })).toBeVisible();
  expect(screen.getAllByRole("columnheader")).toHaveLength(3);
  expect(screen.getByRole("cell", { name: "1,310" })).toBeVisible();
});

test("a table scrolls inside its own card, in a focusable region", () => {
  draw(pick(tableFixtures, 2));

  const region = screen.getByRole("region", {
    name: "Forty rows, twelve columns",
  });
  expect(region).toHaveAttribute("tabindex", "0");
  expect(region).toHaveClass("overflow-auto");
  expect(screen.getAllByRole("columnheader")).toHaveLength(12);
  expect(screen.getAllByRole("row")).toHaveLength(41);
});

test("an empty table says so", () => {
  draw(pick(tableFixtures, 1));

  expect(screen.getByText("No rows.")).toBeVisible();
});

test("a column of figures lines up on the right, a text column does not", () => {
  draw({
    id: "t",
    type: "table",
    columns: ["Name", "Cost"],
    rows: [
      ["a", "$1.50"],
      ["b", "20"],
    ],
  });

  expect(screen.getByRole("columnheader", { name: "Cost" })).toHaveClass(
    "text-right",
  );
  expect(screen.getByRole("columnheader", { name: "Name" })).not.toHaveClass(
    "text-right",
  );
});

test("a short row or an extra cell is tolerated", () => {
  draw({
    id: "t",
    type: "table",
    columns: ["A", "B"],
    rows: [["only"], ["x", "y", "extra"]],
  });

  expect(screen.getByRole("cell", { name: "extra" })).toBeVisible();
});

// --- diff --------------------------------------------------------------------------

test("a diff parser numbers lines, counts changes and drops file headers", () => {
  const diff = parseDiff(
    [
      "diff --git a/f b/f",
      "--- a/f",
      "+++ b/f",
      "@@ -10,3 +20,3 @@",
      " keep",
      "-gone",
      "+new",
      "--not a header",
      "\\ No newline at end of file",
    ].join("\n"),
  );

  expect(diff.added).toBe(1);
  expect(diff.removed).toBe(2);
  expect(diff.lines.map((l) => [l.kind, l.number, l.text])).toEqual([
    ["hunk", null, "@@ -10,3 +20,3 @@"],
    ["context", 20, "keep"],
    ["remove", 11, "gone"],
    ["add", 21, "new"],
    ["remove", 12, "-not a header"],
    ["note", null, "No newline at end of file"],
  ]);
});

test("a diff parser draws a patch with no hunk header and an empty patch", () => {
  expect(parseDiff("+a\n-b").lines).toHaveLength(2);
  expect(parseDiff("").lines).toEqual([]);
  expect(parseDiff("\n").lines).toHaveLength(1);
});

test("a diff shows its path, totals, and a sign on each changed line", () => {
  const { container } = draw(pick(diffFixtures, 0));

  expect(screen.getByText("notes/plan.md")).toBeVisible();
  expect(screen.getByText("Removed:")).toBeInTheDocument();
  expect(container.querySelectorAll('[data-kind="add"]')).toHaveLength(1);
  expect(container.querySelectorAll('[data-kind="remove"]')).toHaveLength(1);
  expect(container.querySelector('[data-kind="add"]')).toHaveTextContent("+");
  expect(container.querySelector('[data-kind="remove"]')).toHaveTextContent(
    "−",
  );
});

test("a long diff scrolls inside its own card", () => {
  const { container } = draw(pick(diffFixtures, 2));

  expect(
    container.querySelectorAll("[data-kind]").length,
  ).toBeGreaterThanOrEqual(500);
  expect(screen.getByRole("region", { name: /Changes to/ })).toHaveClass(
    "overflow-auto",
  );
});

test("an empty diff says so", () => {
  draw(pick(diffFixtures, 1));

  expect(screen.getByText("No changes.")).toBeVisible();
});

test("diff text from an agent is text, never markup", () => {
  const { container } = draw({
    id: "d",
    type: "diff",
    path: "<img src=x onerror=alert(1)>",
    patch: "+<script>alert(1)</script>",
  });

  expect(container.querySelector("script, img")).toBeNull();
  expect(container).toHaveTextContent("<script>alert(1)</script>");
});

// --- image -------------------------------------------------------------------------

test("an image draws from a data URI with its alt text and size", () => {
  draw(pick(imageFixtures, 0));

  const image = screen.getByRole("img", { name: /grey picture/ });
  expect(image.tagName).toBe("IMG");
  expect(image).toHaveAttribute("width", "640");
  expect(image).toHaveAttribute("height", "360");
});

test("an image from Pooka's own assets is drawn", () => {
  draw({
    id: "i",
    type: "image",
    src: "/api/assets/a.png",
    alt: "A",
    width: null,
    height: null,
  });

  expect(screen.getByRole("img", { name: "A" })).toHaveAttribute(
    "src",
    "/api/assets/a.png",
  );
});

test("an image that fails to load shows a broken state with its alt text", () => {
  draw(brokenImage);

  fireEvent.error(screen.getByRole("img", { name: /cost/ }));

  expect(screen.getByText("Image didn't load")).toBeVisible();
  expect(screen.getByText("A chart of this week's cost")).toBeVisible();
  expect(document.querySelector("img")).toBeNull();
});

test.each([
  "https://evil.example.test/pixel.png",
  "//evil.example.test/pixel.png",
  "javascript:alert(1)",
  "/api/assets/../secret",
  "/elsewhere/x.png",
  "/api/assets/",
  "/api/assets/%2e%2e/secret",
  "data:text/html,<script>1</script>",
])("an image with the address %s is never requested", (src) => {
  const { container } = draw({
    id: "i",
    type: "image",
    src,
    alt: "no",
    width: null,
    height: null,
  });

  expect(container.querySelector("img")).toBeNull();
  expect(screen.getByText("Image didn't load")).toBeVisible();
});

// --- buttons -----------------------------------------------------------------------

test("pressing a button reports the Block id and the action", async () => {
  const user = userEvent.setup();
  const onAction = vi.fn();
  draw(buttonsWithDestructive, { onAction });

  await user.click(screen.getByRole("button", { name: "Reject" }));

  expect(onAction).toHaveBeenCalledExactlyOnceWith({
    block_id: "buttons-states",
    action: "reject",
  });
});

test("every style draws a button", () => {
  draw(buttonsWithDestructive);

  expect(screen.getByRole("button", { name: "Approve" })).toHaveClass(
    "bg-primary",
  );
  expect(screen.getByRole("button", { name: "Ask for changes" })).toHaveClass(
    "bg-card",
  );
  expect(screen.getByRole("button", { name: "Reject" })).toHaveClass(
    "bg-destructive",
  );
});

test("disabled buttons can't be pressed", async () => {
  const user = userEvent.setup();
  const onAction = vi.fn();
  draw(buttonsWithDestructive, { onAction, disabled: true });

  for (const button of screen.getAllByRole("button")) {
    expect(button).toBeDisabled();
    await user.click(button);
  }
  expect(onAction).not.toHaveBeenCalled();
});

test("a pending button spins and ignores presses, and the others are off", async () => {
  const user = userEvent.setup();
  const onAction = vi.fn();
  draw(buttonsWithDestructive, { onAction, pendingAction: "approve" });

  const pending = screen.getByRole("button", { name: "Approve" });
  expect(pending).toHaveAttribute("aria-busy", "true");
  expect(pending).toBeEnabled();
  expect(pending.querySelector("svg")).not.toBeNull();
  expect(screen.getByRole("button", { name: "Reject" })).toBeDisabled();

  await user.click(pending);
  await user.click(screen.getByRole("button", { name: "Reject" }));

  expect(onAction).not.toHaveBeenCalled();
});

test("buttons draw without a callback, and an empty list says so", () => {
  draw(pick(buttonsFixtures, 1));
  expect(screen.getByText("Nothing here.")).toBeVisible();
});

test("buttons work without a callback", async () => {
  const user = userEvent.setup();
  draw(pick(buttonsFixtures, 0));

  await user.click(
    within(document.body).getByRole("button", { name: "Approve" }),
  );
});
