import { expect, test } from "vitest";
import {
  clampWidth,
  currentView,
  fitWidths,
  widthLimit,
  shownViews,
  teamLayout,
  visibleSides,
  withView,
  workspaceLayout,
} from "./layout";

test("a Team's default Layout is the Teams list, its current tab and the chat, both side slots open", () => {
  expect(teamLayout).toEqual({
    left: "teams",
    centre: currentView,
    right: "chat",
    open: { left: true, right: true },
  });
});

test("outside a Team the chat slot starts closed", () => {
  expect(workspaceLayout.open).toEqual({ left: true, right: false });
});

test("putting a view in a slot leaves the default untouched", () => {
  const changed = withView(teamLayout, "left", "runs");

  expect(changed.left).toBe("runs");
  expect(teamLayout.left).toBe("teams");
});

test("only the centre can follow the address", () => {
  expect(withView(teamLayout, "left", currentView)).toBe(teamLayout);
  expect(withView(teamLayout, "centre", "page").centre).toBe("page");
});

test("a laptop docks every open side slot", () => {
  expect(
    visibleSides("laptop", { left: true, right: true }, null).docked,
  ).toEqual(["left", "right"]);
});

test("a narrow laptop docks one, and the other only opens over it", () => {
  const both = { left: true, right: true };

  expect(visibleSides("tablet", both, null)).toEqual({
    docked: ["left"],
    overlay: null,
  });
  expect(visibleSides("tablet", both, "right")).toEqual({
    docked: ["left"],
    overlay: "right",
  });
});

test("a phone has no side slots", () => {
  expect(visibleSides("phone", { left: true, right: true }, "left")).toEqual({
    docked: [],
    overlay: null,
  });
});

test("the views on screen are the centre and the side slots that show", () => {
  const visible = visibleSides("laptop", { left: false, right: true }, null);

  expect(shownViews(teamLayout, visible)).toEqual([currentView, "chat"]);
});

test("a window leaves the centre its room, and takes it from the right slot first", () => {
  const widths = { left: 320, right: 520 };

  expect(widthLimit("right", 1280, ["left", "right"], widths)).toBe(520);
  expect(widthLimit("right", 900, ["left", "right"], widths)).toBe(320);
  expect(fitWidths(1100, ["left", "right"], widths)).toEqual({
    left: 320,
    right: 356,
  });
  expect(fitWidths(800, ["right"], widths)).toEqual({ left: 320, right: 388 });
});

test("a slot that is not docked keeps the width it was given", () => {
  expect(fitWidths(800, [], { left: 300, right: 500 })).toEqual({
    left: 300,
    right: 500,
  });
});

test("a width is held between the smallest and the largest", () => {
  expect(clampWidth("left", 10)).toBe(200);
  expect(clampWidth("left", 999)).toBe(320);
  expect(clampWidth("right", 400.4)).toBe(400);
});
