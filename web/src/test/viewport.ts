/** The window's width in a test, as a `min-width` media query sees it. */
export function setViewport(width: number) {
  globalThis.innerWidth = width;
}

/** The width every test starts at: a narrow laptop, jsdom's own default. */
export const startWidth = 1024;

/**
 * jsdom has no layout, so answer `(min-width: Npx)` from the window's width. Changing the
 * width mid-test does not notify listeners: set it before the render.
 */
export function matchMedia(query: string): MediaQueryList {
  const min = /\(min-width:\s*(\d+)px\)/.exec(query);
  return {
    media: query,
    get matches() {
      return min !== null && globalThis.innerWidth >= Number(min[1]);
    },
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  } as unknown as MediaQueryList;
}
