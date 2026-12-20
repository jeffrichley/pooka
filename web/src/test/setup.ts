import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, beforeEach } from "vitest";
import { server } from "./server";
import { matchMedia, setViewport, startWidth } from "./viewport";

beforeEach(() => {
  setViewport(startWidth);
  // The lint tests run in plain Node, which has no storage.
  if (typeof localStorage !== "undefined") localStorage.clear();
});

// A request no handler answers is an error, never a silent pass-through.
beforeAll(() => {
  globalThis.matchMedia = matchMedia;
  server.listen({ onUnhandledFrame: "error" });
});
afterEach(() => {
  cleanup();
  server.resetHandlers();
});
afterAll(() => {
  server.close();
});
