import { defineConfig, devices } from "@playwright/test";

// `vite preview` serves the built app from src/pooka/web_dist/ (`just web-build`).
const port = "4173";
const origin = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: process.env.CI !== undefined,
  reporter: "list",
  use: { baseURL: origin },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npm run preview -- --host 127.0.0.1 --port ${port} --strictPort`,
    url: origin,
    reuseExistingServer: process.env.CI === undefined,
    timeout: 60_000,
  },
});
