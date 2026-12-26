import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { _electron, expect, type ElectronApplication, type Page } from "@playwright/test";

import { en } from "../../src/renderer/i18n/en";

const root = path.resolve(import.meta.dirname, "../..");
export const PASSWORD = "synthetic test password";

export interface Running {
  app: ElectronApplication;
  page: Page;
  close: () => Promise<void>;
}

export async function start(env: Record<string, string> = {}): Promise<Running> {
  const userData = mkdtempSync(path.join(tmpdir(), "tn-desktop-test-"));
  const own = { ...process.env } as Record<string, string>;
  delete own.ELECTRON_RUN_AS_NODE;
  const app = await _electron.launch({
    // Several windows run at once: one that lies behind another still counts as visible.
    args: ["--disable-features=CalculateNativeWinOcclusion", path.join(root, "dist-dev", "main", "main.cjs")], cwd: root,
    env: { ...own, TN_DEV_SIDECAR: path.join(root, "tests", "mock-sidecar.mjs"), TN_DEV_NODE: process.execPath, TN_DEV_USER_DATA: userData, ...env },
  });
  const page = await app.firstWindow();
  return {
    app, page,
    close: async () => {
      await app.close();
      rmSync(userData, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
    },
  };
}

export async function logIn(page: Page, username = "kavitha.test"): Promise<void> {
  await page.getByLabel(en.login.username).fill(username);
  await page.getByLabel(en.login.password, { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: en.login.submit }).click();
  await expect(page.getByRole("navigation")).toBeVisible();
}

/** The next file dialog answers with this path. */
export async function answerDialog(app: ElectronApplication, chosen: string): Promise<void> {
  await app.evaluate(({ dialog }, file) => {
    dialog.showOpenDialog = () => Promise.resolve({ canceled: false, filePaths: [file] });
  }, chosen);
}

export async function openCase(page: Page, crime = "SYN 014/2026"): Promise<void> {
  await page.getByRole("navigation").getByRole("button", { name: en.nav.cases, exact: true }).click();
  await page.getByRole("button", { name: crime }).first().click();
  await expect(page.getByRole("heading", { name: en.cases.guidance })).toBeVisible();
}
export const goTo = (page: Page, name: string): Promise<void> =>
  page.getByRole("navigation").getByRole("button", { name, exact: true }).click();
