import { defineConfig, devices } from "@playwright/test";

// Integration config: drives the real React UI against the REAL FastAPI backend.
// Uses test-only deterministic embeddings and a mocked provider transport (both
// refused in production) so it covers indexing and a full send without network.
//
//   npm run e2e:integration
//
// The backend runs with a fixed AEGIS_API_TOKEN (the shell-provided token path)
// and a unique temporary data directory per run; egress stays disabled.

const TOKEN = "e2e-integration-token-0123456789abcdef";
const API_PORT = 8799;
const API_BASE = `http://127.0.0.1:${API_PORT}/api/v1`;
// Unique per run so a previous run's locked SQLite file can never block a new run.
const DATA_DIR = `.e2e-integration-data-${Date.now()}`;

export default defineConfig({
  testDir: "./e2e-integration",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: "http://127.0.0.1:5174",
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
  },
  webServer: [
    {
      command: "..\\.venv\\Scripts\\python.exe -m app",
      url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        PYTHONPATH: "..\\backend",
        AEGIS_API_TOKEN: TOKEN,
        AEGIS_DATA_DIR: DATA_DIR,
        AEGIS_HOST: "127.0.0.1",
        AEGIS_PORT: String(API_PORT),
        AEGIS_ENVIRONMENT: "development",
        AEGIS_DEV_MODE: "false",
        AEGIS_EXTERNAL_EGRESS_ENABLED: "true",
        // This integration flow targets upload/scan contracts, not the name
        // model; disable D4 name detection explicitly because this source-run
        // server does not bundle/provision the model snapshot.
        AEGIS_NAME_DETECTION_ENABLED: "false",
        // Test-only seams so the one-screen Ask flow can run end to end against
        // the real backend with no network. Refused in production.
        AEGIS_MOCK_PROVIDER: "true",
        AEGIS_MOCK_EMBEDDINGS: "true",
        // Test-only: the mocked provider reports if either phrase reaches it. The
        // A1 test hides exactly these, so a leak would show up in the answer.
        AEGIS_MOCK_PROVIDER_FORBID: "Confidential Alpha,Confidential Beta",
        AEGIS_ALLOW_IN_MEMORY_CREDENTIALS: "true",
        AEGIS_EGRESS_USER_CONTROLLED: "false",
        AEGIS_LOG_LEVEL: "WARNING",
        // The integration UI runs on 5174 (to avoid clashing with a dev server),
        // so its browser origin must be allowed by backend CORS.
        AEGIS_EXTRA_ORIGINS: "http://127.0.0.1:5174,http://localhost:5174",
      },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5174",
      url: "http://127.0.0.1:5174",
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        VITE_AEGIS_TOKEN: TOKEN,
        VITE_API_BASE: API_BASE,
      },
    },
  ],
});
