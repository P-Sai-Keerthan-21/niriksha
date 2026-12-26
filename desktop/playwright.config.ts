import { defineConfig } from "@playwright/test";

/** Real Electron, the dev build, and the synthetic sidecar. Nothing is downloaded. */
export default defineConfig({
  testDir: "tests/e2e",
  timeout: 60_000,
  expect: { timeout: 8_000 },
  // Every test has its own window, engine and folder. The real run stays alone.
  fullyParallel: true,
  workers: process.env.TN_TEST_ENDPOINT ? 1 : 5,
  reporter: "list",
  outputDir: "test-results",
  projects: [
    { name: "flows", testMatch: "flows.spec.ts" },
    { name: "screens", testMatch: "screens.spec.ts", timeout: 300_000 },
    // Only through backend/tests/test_desktop_integration.py.
    ...(process.env.TN_TEST_ENDPOINT ? [{ name: "real", testMatch: "real.spec.ts", timeout: 600_000 }] : []),
    // Only through backend/scripts/check_full_start.py.
    ...(process.env.TN_TEST_FULL ? [{ name: "full", testMatch: "full.spec.ts", timeout: 500_000 }] : []),
  ],
});
