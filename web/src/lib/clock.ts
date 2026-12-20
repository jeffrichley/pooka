import { useSyncExternalStore } from "react";

/**
 * Where a component gets the time. A component never reads the system clock itself: it is
 * handed a `Clock`, so a test or the gallery decides what time it is and when it moves on.
 * (The Python side does the same with `pooka.clock.Clock`.)
 */
export interface Clock {
  /** Milliseconds since the epoch. */
  now: () => number;
  /** Calls `onTick` each time the time has moved on. Returns the way to stop. */
  subscribe: (onTick: () => void) => () => void;
}

/** A clock that only moves when told to: for tests and the gallery. */
export interface ManualClock extends Clock {
  /** Moves the time on by `ms` and tells everyone listening. */
  advance: (ms: number) => void;
}

/** A clock standing at `start` (epoch milliseconds) until `advance` moves it. */
export function manualClock(start: number): ManualClock {
  let current = start;
  const listeners = new Set<() => void>();
  return {
    now: () => current,
    subscribe: (onTick) => {
      listeners.add(onTick);
      return () => {
        listeners.delete(onTick);
      };
    },
    advance: (ms) => {
      current += ms;
      listeners.forEach((listener) => {
        listener();
      });
    },
  };
}

/** The clock's time, drawn again each time it moves on. */
export function useNow(clock: Clock): number {
  return useSyncExternalStore(clock.subscribe, clock.now);
}
