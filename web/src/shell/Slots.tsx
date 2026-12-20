import { X } from "lucide-react";
import { useEffect, useRef, type CSSProperties, type ReactNode } from "react";
import { Divider } from "./Divider";
import {
  currentView,
  viewIds,
  viewLabels,
  type Layout,
  type SideSlot,
  type SlotName,
  type SlotView,
  type ViewId,
  type Visible,
} from "./layout";

const slotNames: Record<SlotName, string> = {
  left: "Left slot",
  centre: "Centre slot",
  right: "Right slot",
};

export const selectClass =
  "min-h-11 min-w-0 rounded-md border border-input bg-card px-2 text-base md:pointer-fine:min-h-9";

/** Which view a slot holds, and a way to change it. Any view can go in any slot. */
function ViewPicker({
  slot,
  value,
  onChange,
}: {
  slot: SlotName;
  value: SlotView;
  onChange: (view: SlotView) => void;
}) {
  return (
    <select
      aria-label={`View in ${slotNames[slot].toLowerCase()}`}
      value={value}
      onChange={(event) => {
        onChange(event.target.value as SlotView);
      }}
      className={selectClass}
    >
      {slot === "centre" && <option value={currentView}>Current view</option>}
      {viewIds.map((id: ViewId) => (
        <option key={id} value={id}>
          {viewLabels[id]}
        </option>
      ))}
    </select>
  );
}

function SlotHeader({
  slot,
  value,
  onChange,
  tools,
  end,
}: {
  slot: SlotName;
  value: SlotView;
  onChange: (view: SlotView) => void;
  tools?: ReactNode;
  end?: ReactNode;
}) {
  return (
    <div className="flex items-center gap-2 border-b border-border px-3 py-1">
      <ViewPicker slot={slot} value={value} onChange={onChange} />
      {tools}
      <div className="ml-auto">{end}</div>
    </div>
  );
}

/** The width a side slot is given, as a custom property the classes read. */
function widthStyle(width: number): CSSProperties {
  return { "--slot-width": `${String(width)}px` } as CSSProperties;
}

/** The scrolling body of a slot, reachable from the keyboard. */
function SlotBody({ slot, children }: { slot: SlotName; children: ReactNode }) {
  return (
    <div
      role="region"
      aria-label={slotNames[slot]}
      tabIndex={0}
      className="min-h-0 flex-1 overflow-y-auto p-4"
    >
      {children}
    </div>
  );
}

/** A side slot opened over the centre: it appears in place, with a scrim behind it. */
function SideOverlay({
  side,
  width,
  contained,
  onClose,
  children,
}: {
  side: SideSlot;
  width: number;
  contained: boolean;
  onClose: () => void;
  children: ReactNode;
}) {
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Take focus on open, and give it back to whatever had it (the toggle) on close.
    // A contained stage (the gallery) is a picture of the overlay and keeps focus where it is.
    if (contained) return;
    const before = document.activeElement;
    panel.current?.focus();
    return () => {
      if (before instanceof HTMLElement) before.focus();
    };
  }, [contained]);

  return (
    <div className={contained ? "absolute inset-0 z-20" : "fixed inset-0 z-20"}>
      <button
        type="button"
        aria-hidden="true"
        tabIndex={-1}
        onClick={onClose}
        className="absolute inset-0 bg-background/80"
      />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label={slotNames[side]}
        tabIndex={-1}
        style={widthStyle(width)}
        onKeyDown={(event) => {
          if (event.key === "Escape") onClose();
        }}
        className={`absolute inset-y-0 flex w-(--slot-width) max-w-full flex-col bg-card pt-safe pb-safe ${
          side === "left"
            ? "left-0 border-r border-border pl-safe"
            : "right-0 border-l border-border pr-safe"
        }`}
      >
        {children}
      </div>
    </div>
  );
}

export interface SlotsProps {
  layout: Layout;
  visible: Visible;
  widths: Record<SideSlot, number>;
  onWidth: (side: SideSlot, width: number) => void;
  onView: (slot: SlotName, view: SlotView) => void;
  onCloseOverlay: () => void;
  /** What a slot shows. The centre's "current view" is the address's own screen. */
  renderView: (slot: SlotName, view: SlotView) => ReactNode;
  /** Extra controls in a side slot's header, such as the Team switcher. */
  renderTools?: (slot: SideSlot) => ReactNode;
  /** Draw inside a box of its own, not the window (the gallery): no `main`, no stolen focus. */
  contained?: boolean;
}

/**
 * The three slots side by side: left, centre and right. The centre always shows; a side
 * slot is docked beside it, or (on a narrow laptop) opened over it. It knows nothing of the
 * window: it draws what `visible` says.
 */
export function Slots({
  layout,
  visible,
  widths,
  onWidth,
  onView,
  onCloseOverlay,
  renderView,
  renderTools,
  contained = false,
}: SlotsProps) {
  const Centre = contained ? "div" : "main";
  const docked = (side: SideSlot) => visible.docked.includes(side);

  function side(slot: SideSlot, overlay: boolean) {
    return (
      <>
        <SlotHeader
          slot={slot}
          value={layout[slot]}
          onChange={(view) => {
            onView(slot, view);
          }}
          tools={renderTools?.(slot)}
          end={
            overlay && (
              <button
                type="button"
                aria-label={`Close ${slotNames[slot].toLowerCase()}`}
                onClick={onCloseOverlay}
                className="inline-flex size-11 items-center justify-center rounded-md hover:bg-muted md:pointer-fine:size-9"
              >
                <X aria-hidden="true" className="size-5" />
              </button>
            )
          }
        />
        <SlotBody slot={slot}>{renderView(slot, layout[slot])}</SlotBody>
      </>
    );
  }

  return (
    <div className="relative flex min-h-0 flex-1 pr-safe pl-safe pb-safe">
      {docked("left") && (
        <>
          <div
            style={widthStyle(widths.left)}
            className="flex w-(--slot-width) shrink-0 flex-col"
          >
            {side("left", false)}
          </div>
          <Divider
            side="left"
            width={widths.left}
            onChange={(width) => {
              onWidth("left", width);
            }}
          />
        </>
      )}
      <Centre className="flex min-w-0 flex-1 flex-col">
        <SlotHeader
          slot="centre"
          value={layout.centre}
          onChange={(view) => {
            onView("centre", view);
          }}
        />
        <SlotBody slot="centre">{renderView("centre", layout.centre)}</SlotBody>
      </Centre>
      {docked("right") && (
        <>
          <Divider
            side="right"
            width={widths.right}
            onChange={(width) => {
              onWidth("right", width);
            }}
          />
          <div
            style={widthStyle(widths.right)}
            className="flex w-(--slot-width) shrink-0 flex-col"
          >
            {side("right", false)}
          </div>
        </>
      )}
      {visible.overlay !== null && (
        <SideOverlay
          side={visible.overlay}
          width={widths[visible.overlay]}
          contained={contained}
          onClose={onCloseOverlay}
        >
          {side(visible.overlay, true)}
        </SideOverlay>
      )}
    </div>
  );
}
