/**
 * A Team's Layout (GLOSSARY.md, ADR 0012): which view sits in which slot, and which side
 * slots start open. It is a typed document with a fixture default. In S2 it lives in the
 * browser for the session only; the Team's stored shape and rearranging as a Change come
 * later. Widths and quick closes are not part of it: they are the browser's own view state
 * (`slot-prefs.ts`).
 */

/** Every view that can sit in a slot, by id. A view lands in the app by being added here. */
export const viewIds = [
  "teams",
  "inbox",
  "page",
  "chat",
  "lists",
  "runs",
  "changelog",
  "run-transcript",
  "settings",
] as const;

export type ViewId = (typeof viewIds)[number];

export const viewLabels: Record<ViewId, string> = {
  teams: "Teams",
  inbox: "Inbox",
  page: "Page",
  chat: "Chat",
  lists: "Lists",
  runs: "Runs",
  changelog: "Changelog",
  "run-transcript": "Run transcript",
  settings: "Settings",
};

/** The centre can follow the address instead of holding a view of its own. */
export const currentView = "current";

export type SlotView = ViewId | typeof currentView;

export type SlotName = "left" | "centre" | "right";
export type SideSlot = "left" | "right";

export interface Layout {
  left: ViewId;
  centre: SlotView;
  right: ViewId;
  /** Which side slots start open. The centre is always shown. */
  open: Record<SideSlot, boolean>;
}

/** A Team starts with the Teams list, the Team's current tab, and chat with its Lead. */
export const teamLayout: Layout = {
  left: "teams",
  centre: currentView,
  right: "chat",
  open: { left: true, right: true },
};

/** Outside a Team there is no Lead to talk to yet, so the chat starts closed. */
export const workspaceLayout: Layout = {
  ...teamLayout,
  open: { left: true, right: false },
};

/** The Layout with one slot holding another view. */
export function withView(
  layout: Layout,
  slot: SlotName,
  view: SlotView,
): Layout {
  if (slot === "centre") return { ...layout, centre: view };
  if (view === currentView) return layout;
  return { ...layout, [slot]: view };
}

export const sides: readonly SideSlot[] = ["left", "right"];

/** Pane widths in px (DESIGN.md): the dividers drag between these. */
export const slotLimits: Record<
  SideSlot,
  { min: number; max: number; start: number }
> = {
  left: { min: 200, max: 320, start: 240 },
  right: { min: 320, max: 520, start: 380 },
};

/** A key press on a divider moves it this far. */
export const dividerStep = 16;

export function clampWidth(side: SideSlot, width: number): number {
  const { min, max } = slotLimits[side];
  return Math.min(max, Math.max(min, Math.round(width)));
}

/**
 * How wide the window is: a phone (one column), a narrow laptop (the centre plus one side
 * slot) or a laptop (three slots).
 */
export type Mode = "phone" | "tablet" | "laptop";

/** Which side slots are on screen: docked beside the centre, or over it. */
export interface Visible {
  docked: readonly SideSlot[];
  overlay: SideSlot | null;
}

/**
 * Where the side slots are. A laptop docks every open slot. A narrow laptop docks the
 * first open one, and the other can only be opened over the centre, by `overlay`.
 */
export function visibleSides(
  mode: Mode,
  open: Record<SideSlot, boolean>,
  overlay: SideSlot | null,
): Visible {
  if (mode === "phone") return { docked: [], overlay: null };
  const wanted = sides.filter((side) => open[side]);
  if (mode === "laptop") return { docked: wanted, overlay: null };
  const docked = wanted.slice(0, 1);
  return {
    docked,
    overlay: overlay !== null && !docked.includes(overlay) ? overlay : null,
  };
}

/** The views on screen, so a tab can step aside for a view that is already showing. */
export function shownViews(
  layout: Layout,
  visible: Visible,
): readonly SlotView[] {
  const shown: SlotView[] = [layout.centre];
  for (const side of sides) {
    if (visible.docked.includes(side) || visible.overlay === side) {
      shown.push(layout[side]);
    }
  }
  return shown;
}
