import { defineConfig, devices } from "@playwright/test";

/**
 * Playwright runs against the dev stack started by `make up`.
 *
 * Caddy in dev uses a self-signed cert; `ignoreHTTPSErrors: true` allows the
 * browser to accept it. `BASE_URL` lets CI swap to a staging URL if needed.
 */
export default defineConfig({
  testDir: "./tests",
  fullyParallel: false, // Tests share a DB; serialize to keep them deterministic.
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: process.env.CI ? "github" : "list",
  timeout: 60_000,
  expect: {
    timeout: 10_000,
  },
  use: {
    baseURL: process.env.BASE_URL || "https://localhost",
    ignoreHTTPSErrors: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
    actionTimeout: 10_000,
    navigationTimeout: 30_000,
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
