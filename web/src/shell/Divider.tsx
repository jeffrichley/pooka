import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { cn } from "@/lib/utils";
import { dividerStep, slotLimits, type SideSlot } from "./layout";

/** A pointer that can be captured so a drag keeps going outside the divider. */
interface Capturable {
  setPointerCapture?: (pointerId: number) => void;
}

/**
 * The divider beside a side slot: a window splitter (WAI-ARIA). Drag it, or focus it and use
 * the arrow keys, between the slot's smallest and largest width. Home and End jump to
 * either end. A slot on the left grows as the divider moves right; a slot on the right
 * grows as it moves left.
 */
export function Divider({
  side,
  width,
  max,
  onChange,
}: {
  side: SideSlot;
  width: number;
  /** The widest the slot can be now: its own largest, or less when the window is narrow. */
  max: number;
  onChange: (width: number) => void;
}) {
  const { min } = slotLimits[side];
  const direction = side === "left" ? 1 : -1;
  const drag = useRef<{ from: number; width: number } | null>(null);
  const [dragging, setDragging] = useState(false);

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    const target: Capturable = event.currentTarget;
    target.setPointerCapture?.(event.pointerId);
    drag.current = { from: event.clientX, width };
    setDragging(true);
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (drag.current === null) return;
    onChange(
      drag.current.width + direction * (event.clientX - drag.current.from),
    );
  }

  function onPointerEnd() {
    drag.current = null;
    setDragging(false);
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const grow = side === "left" ? "ArrowRight" : "ArrowLeft";
    const shrink = side === "left" ? "ArrowLeft" : "ArrowRight";
    if (event.key === grow) onChange(width + dividerStep);
    else if (event.key === shrink) onChange(width - dividerStep);
    else if (event.key === "Home") onChange(min);
    else if (event.key === "End") onChange(max);
    else return;
    event.preventDefault();
  }

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={`Resize ${side} slot`}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={width}
      tabIndex={0}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerEnd}
      onPointerCancel={onPointerEnd}
      onKeyDown={onKeyDown}
      className="group relative flex w-3 shrink-0 cursor-col-resize touch-none justify-center"
    >
      <div
        aria-hidden="true"
        className={cn(
          "h-full w-px bg-border group-hover:bg-ring group-focus-visible:bg-ring",
          dragging && "bg-ring",
        )}
      />
      <div
        aria-hidden="true"
        className={cn(
          "absolute top-1/2 h-8 w-1.25 -translate-y-1/2 rounded-full bg-input group-hover:bg-ring group-focus-visible:bg-ring",
          dragging && "bg-ring",
        )}
      />
    </div>
  );
}
