import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Where `pooka serve` looks for the built app (src/pooka/web_dist/, gitignored).
const webDist = path.resolve(import.meta.dirname, "../src/pooka/web_dist");

// A dev install's web port (`Config.defaults(dev=True)`); POOKA_DEV_URL points the dev
// server at another.
const devInstall = process.env.POOKA_DEV_URL ?? "http://127.0.0.1:8430";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  build: { outDir: webDist, emptyOutDir: true },
  server: { proxy: { "/api": devInstall } },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}", "lint/**/*.test.ts"],
    setupFiles: ["./src/test/setup.ts"],
    // No mock leaks from one test into the next (handbook testing.md).
    restoreMocks: true,
  },
});
