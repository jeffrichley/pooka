import { useState } from "react";
import { clampWidth, slotLimits, type SideSlot } from "./layout";

/**
 * The browser's own view state for the slots: how wide each side slot is, and whether the
 * Person has opened or closed it. It is kept in `localStorage`, per browser, and is never
 * part of a Layout. A side slot with no choice of its own follows the Layout.
 */
export interface SlotPrefs {
  width: Record<SideSlot, number>;
  open: Record<SideSlot, boolean | undefined>;
}

export const slotPrefsKey = "pooka.slots";

const fresh: SlotPrefs = {
  width: { left: slotLimits.left.start, right: slotLimits.right.start },
  open: { left: undefined, right: undefined },
};

function readNumber(value: unknown, side: SideSlot): number {
  return typeof value === "number" && Number.isFinite(value)
    ? clampWidth(side, value)
    : slotLimits[side].start;
}

function readFlag(value: unknown): boolean | undefined {
  return typeof value === "boolean" ? value : undefined;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

/** What storage holds, made safe: anything unreadable or out of range is the default. */
export function readSlotPrefs(storage: Storage): SlotPrefs {
  try {
    const saved: unknown = JSON.parse(storage.getItem(slotPrefsKey) ?? "null");
    if (!isRecord(saved)) return fresh;
    const width = isRecord(saved.width) ? saved.width : {};
    const open = isRecord(saved.open) ? saved.open : {};
    return {
      width: {
        left: readNumber(width.left, "left"),
        right: readNumber(width.right, "right"),
      },
      open: { left: readFlag(open.left), right: readFlag(open.right) },
    };
  } catch {
    return fresh;
  }
}

function write(storage: Storage, prefs: SlotPrefs) {
  try {
    storage.setItem(slotPrefsKey, JSON.stringify(prefs));
  } catch {
    // Storage that is full or switched off: the choice lasts until the page closes.
  }
}

export interface SlotPrefsControls {
  prefs: SlotPrefs;
  setWidth: (side: SideSlot, width: number) => void;
  setOpen: (side: SideSlot, open: boolean) => void;
}

export function useSlotPrefs(): SlotPrefsControls {
  const [prefs, setPrefs] = useState(() => readSlotPrefs(localStorage));

  function update(change: (current: SlotPrefs) => SlotPrefs) {
    setPrefs((current) => {
      const next = change(current);
      write(localStorage, next);
      return next;
    });
  }

  return {
    prefs,
    setWidth: (side, width) => {
      update((current) => ({
        ...current,
        width: { ...current.width, [side]: clampWidth(side, width) },
      }));
    },
    setOpen: (side, open) => {
      update((current) => ({
        ...current,
        open: { ...current.open, [side]: open },
      }));
    },
  };
}
