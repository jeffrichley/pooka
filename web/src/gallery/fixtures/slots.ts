import {
  teamLayout,
  visibleSides,
  withView,
  workspaceLayout,
  type Layout,
  type Mode,
  type SideSlot,
  type ViewId,
  type Visible,
} from "@/shell/layout";
import type { TeamSummary } from "@/api/teams";
import { research, shellTeams } from "./shell";

/** One arrangement of the slots, for the gallery's "Slots" sections and the tests. */
export interface SlotFixture {
  id: string;
  name: string;
  /** The window the arrangement is drawn for. */
  mode: Exclude<Mode, "phone">;
  /** The window's width in px: the stage is as wide. */
  width: number;
  layout: Layout;
  visible: Visible;
  widths: Record<SideSlot, number>;
  /** The Team the address is in, if any. */
  team: TeamSummary | undefined;
  /** The view the address shows in a centre that follows it. */
  address: ViewId;
}

const startWidths = { left: 240, right: 380 };

function fixture(
  fields: Omit<SlotFixture, "visible"> & {
    open?: Record<SideSlot, boolean>;
    overlay?: SideSlot;
  },
): SlotFixture {
  const { open, overlay, ...rest } = fields;
  return {
    ...rest,
    visible: visibleSides(rest.mode, open ?? rest.layout.open, overlay ?? null),
  };
}

export const slotFixtures: readonly SlotFixture[] = [
  fixture({
    id: "team-default",
    name: "A Team's default: Teams, its Page, the Lead's chat",
    mode: "laptop",
    width: 1280,
    layout: teamLayout,
    widths: startWidths,
    team: research,
    address: "page",
  }),
  fixture({
    id: "chat-closed",
    name: "The chat slot closed",
    mode: "laptop",
    width: 1280,
    layout: teamLayout,
    open: { left: true, right: false },
    widths: startWidths,
    team: research,
    address: "page",
  }),
  fixture({
    id: "widened",
    name: "Both dividers dragged to their widest",
    mode: "laptop",
    width: 1280,
    layout: teamLayout,
    widths: { left: 320, right: 520 },
    team: research,
    address: "lists",
  }),
  fixture({
    id: "rearranged",
    name: "Rearranged: Lists on the left, Settings in the centre, the Page on the right",
    mode: "laptop",
    width: 1280,
    layout: withView(
      withView(withView(teamLayout, "left", "lists"), "centre", "settings"),
      "right",
      "page",
    ),
    widths: startWidths,
    team: research,
    address: "lists",
  }),
  fixture({
    id: "inbox",
    name: "The inbox: the chat slot closed until it is opened",
    mode: "laptop",
    width: 1280,
    layout: workspaceLayout,
    widths: startWidths,
    team: undefined,
    address: "inbox",
  }),
  fixture({
    id: "inbox-chat",
    name: "The inbox with the chat open: the last Team's chat, and a Team switcher",
    mode: "laptop",
    width: 1280,
    layout: workspaceLayout,
    open: { left: true, right: true },
    widths: startWidths,
    team: undefined,
    address: "inbox",
  }),
  fixture({
    id: "narrow",
    name: "A narrow laptop (768 to 1279px): the centre and one side slot",
    mode: "tablet",
    width: 1000,
    layout: teamLayout,
    widths: startWidths,
    team: research,
    address: "page",
  }),
  fixture({
    id: "narrow-overlay",
    name: "A narrow laptop with the other side slot opened over the centre",
    mode: "tablet",
    width: 1000,
    layout: teamLayout,
    overlay: "right",
    widths: startWidths,
    team: research,
    address: "page",
  }),
];

/** The Teams the stages draw from, so the Team switcher has something to switch. */
export const slotTeams = shellTeams;
