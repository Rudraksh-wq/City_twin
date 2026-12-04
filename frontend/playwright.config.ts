import { defineConfig } from "@playwright/test";

// Both servers run with the mock model and mock weather, and the map uses the cached roads,
// so this test needs no key and no network.
const env = { LLM_PROVIDER: "mock", WEATHER_PROVIDER: "mock" };

export default defineConfig({
  testDir: "e2e",
  timeout: 480_000, // CI draws the map in software, which makes every click slow
  expect: { timeout: 90_000 },
  workers: 1,
  use: { baseURL: "http://localhost:5173", viewport: { width: 1440, height: 900 } },
  webServer: [
    {
      command: "uv run uvicorn citycare.api.app:app --port 8000",
      cwd: "..",
      url: "http://127.0.0.1:8000/api/health",
      timeout: 120_000,
      reuseExistingServer: false,
      env,
    },
    { command: "npm run dev", url: "http://localhost:5173", reuseExistingServer: false },
  ],
});
