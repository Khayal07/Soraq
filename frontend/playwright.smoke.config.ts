import { existsSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

const API_PORT = 8100;
const PORT = 3101;
const python = ["../backend/.venv/Scripts/python.exe", "../backend/.venv/bin/python"].find(existsSync) ?? "python";

/**
 * Runs against the real local API and database, on ports of their own. LLM_API_KEY is blank, which
 * wins over .env, so these tests never cost money.
 */
export default defineConfig({
  testDir: "tests/smoke",
  fullyParallel: true,
  workers: 4,
  reporter: [["list"]],
  use: { ...devices["Desktop Chrome"], baseURL: `http://localhost:${PORT}` },
  webServer: [
    {
      command: `"${python}" -m uvicorn app.main:app --app-dir ../backend --port ${API_PORT}`,
      url: `http://127.0.0.1:${API_PORT}/health`,
      env: { LLM_API_KEY: "" },
    },
    {
      command: `npx next start --port ${PORT}`,
      port: PORT,
      env: { API_BASE_URL: `http://127.0.0.1:${API_PORT}` },
    },
  ],
});
