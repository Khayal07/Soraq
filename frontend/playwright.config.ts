import { defineConfig, devices } from "@playwright/test";

const PORT = 3100;

/** The tests run against the production build ("npm run build" first), with a mocked API and map. */
export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  workers: 5,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: "retain-on-failure",
    // The map moves at once, so no test has to guess how long it takes.
    contextOptions: { reducedMotion: "reduce" },
  },
  projects: [
    {
      name: "phone",
      use: { ...devices["Desktop Chrome"], viewport: { width: 375, height: 812 }, hasTouch: true },
    },
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } },
    },
  ],
  webServer: {
    command: `npx next start --port ${PORT}`,
    port: PORT,
    // Nothing listens there. A test that forgets to mock the API fails instead of costing money.
    env: { API_BASE_URL: "http://127.0.0.1:9" },
  },
});
