/**
 * The gallery's sections, in page order. Kept apart from the components so the browser
 * check can import the list without loading the app.
 */
export const gallerySectionIds = [
  "empty-state",
  "team-chip",
  "signed-out",
] as const;

export type GallerySectionId = (typeof gallerySectionIds)[number];
