import { useSyncExternalStore } from "react";
import type { Mode } from "./layout";

// The two breakpoints of the shell (DESIGN.md): 768px is Tailwind's `md`, and 1280px is
// the shell's own second one.
const tabletQuery = "(min-width: 768px)";
const laptopQuery = "(min-width: 1280px)";

function subscribe(onChange: () => void): () => void {
  const lists = [tabletQuery, laptopQuery].map((query) =>
    globalThis.matchMedia(query),
  );
  for (const list of lists) list.addEventListener("change", onChange);
  return () => {
    for (const list of lists) list.removeEventListener("change", onChange);
  };
}

function snapshot(): Mode {
  if (globalThis.matchMedia(laptopQuery).matches) return "laptop";
  return globalThis.matchMedia(tabletQuery).matches ? "tablet" : "phone";
}

function subscribeToResize(onChange: () => void): () => void {
  globalThis.addEventListener("resize", onChange);
  return () => {
    globalThis.removeEventListener("resize", onChange);
  };
}

/** The window's width in px, kept up to date as it is resized. */
export function useWindowWidth(): number {
  return useSyncExternalStore(subscribeToResize, () => globalThis.innerWidth);
}

/** How wide the window is, kept up to date as it is resized. */
export function useMode(): Mode {
  return useSyncExternalStore(subscribe, snapshot);
}
