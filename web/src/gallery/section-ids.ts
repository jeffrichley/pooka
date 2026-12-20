/**
 * The gallery's sections, in page order. Kept apart from the components so the browser
 * check can import the list without loading the app.
 */
export const gallerySectionIds = [
  "empty-state",
  "team-chip",
  "signed-out",
  "markdown-block",
  "key-value-block",
  "link-block",
  "table-block",
  "diff-block",
  "image-block",
  "buttons-block",
  "unknown-block",
  "hostile-block",
  "teams-nav",
  "inbox",
  "team-views",
  "settings-frames",
  "other-frames",
  "run-row",
  "transcript",
  "slots-laptop",
  "slots-narrow",
] as const;

export type GallerySectionId = (typeof gallerySectionIds)[number];

/** The two widths a phone and a laptop give: the gallery's preview toggle and the browser check's viewports. */
export const galleryWidths = [390, 1280] as const;
