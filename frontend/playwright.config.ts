/**
 * End-to-end tests in a real browser against a real backend (mock AI mode).
 * Starts its own servers on separate ports with a FRESH temporary database, so it never
 * touches your local complyx.db:   npm run test:e2e
 */
import { defineConfig, devices } from "@playwright/test";
import os from "node:os";
import path from "node:path";

const RUN = path.join(os.tmpdir(), `complyx-e2e-${Date.now()}`);
const API_PORT = 8001;
const WEB_PORT = 5174;
const repo = path.resolve(import.meta.dirname, "..");
const python = process.platform === "win32" ? path.join(repo, ".venv", "Scripts", "python.exe") : path.join(repo, ".venv", "bin", "python");

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  outputDir: path.join(RUN, "results"),
  use: { baseURL: `http://localhost:${WEB_PORT}`, trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 1000 } }, testIgnore: /responsive\.spec\.ts/ },
    { name: "mobile", use: { ...devices["Pixel 7"] }, dependencies: ["desktop"], testMatch: /responsive\.spec\.ts/ },
  ],
  webServer: [
    {
      command: `"${python}" -m uvicorn backend.app.main:app --port ${API_PORT}`,
      cwd: repo,
      url: `http://localhost:${API_PORT}/health`,
      reuseExistingServer: false,
      env: {
        DATABASE_URL: `sqlite:///${path.join(RUN, "e2e.db").replace(/\\/g, "/")}`,
        UPLOAD_DIR: path.join(RUN, "uploads"),
        LLM_MODE: "mock",
        CORS_ORIGINS: `http://localhost:${WEB_PORT}`,
      },
    },
    {
      // --bypass-lock: allowed to run next to your own `npm run dev` (separate port + backend)
      command: `npx vite --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      env: { VITE_API_BASE_URL: `http://localhost:${API_PORT}` },
    },
  ],
});
