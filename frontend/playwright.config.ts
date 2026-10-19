import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 45000,
  use: {
    baseURL: "http://127.0.0.1:5178",
    channel: process.env.PLAYWRIGHT_CHANNEL || "chrome",
    headless: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  outputDir: "/tmp/portfolio-admin-e2e-results",
  webServer: [
    {
      command:
        "../backend/.venv/bin/python -m uvicorn tests.e2e_server:app --app-dir ../backend --host 127.0.0.1 --port 8848",
      url: "http://127.0.0.1:8848/api/health",
      reuseExistingServer: false,
      timeout: 30000,
    },
    {
      command:
        "PORTFOLIO_API_TARGET=http://127.0.0.1:8848 npm run dev -- --port 5178",
      url: "http://127.0.0.1:5178",
      reuseExistingServer: false,
      timeout: 30000,
    },
  ],
});
