import { defineConfig } from "@playwright/test";

/*
 * Browser checks that run in CI on every pull request. These specs mock the API in the browser,
 * so only the Vite dev server is needed (no Python backend or database). Specs that need the
 * e2e backend (admin review, assistant) stay in playwright.config.ts for local runs.
 */
export default defineConfig({
  testDir: "./e2e",
  testMatch: ["article-layout.spec.ts", "article-reading.spec.ts"],
  fullyParallel: true,
  workers: process.env.CI ? 2 : undefined,
  forbidOnly: !!process.env.CI,
  timeout: 45000,
  reporter: process.env.CI ? [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]] : "list",
  use: {
    baseURL: "http://127.0.0.1:5179",
    headless: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  outputDir: "test-results",
  webServer: {
    command: "npm run dev -- --port 5179 --strictPort --host 127.0.0.1",
    url: "http://127.0.0.1:5179",
    reuseExistingServer: false,
    timeout: 60000,
  },
});
