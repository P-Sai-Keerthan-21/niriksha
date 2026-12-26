// The whole program: this window starts the real backend, which starts PostgreSQL and Ollama.
// Only through backend/scripts/check_full_start.py, which makes the database and the users.
import { createHash } from "node:crypto";
import { mkdirSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

import { en } from "../../src/renderer/i18n/en";
import { answerDialog, goTo, start } from "./app";

const given = (name: string): string => process.env[name] ?? "";

test("from the start of the program to its end", async () => {
  const out = given("TN_SHOTS");
  mkdirSync(out, { recursive: true });
  const { app, page, close } = await start({ TN_DEV_NODE: given("TN_DEV_NODE"), TN_DEV_SIDECAR: given("TN_DEV_SIDECAR") });
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  const shot = (name: string) => page.screenshot({ path: path.join(out, `full-${name}.png`) });
  const logIn = async (user: string): Promise<void> => {
    await page.getByLabel(en.login.username).fill(user, { timeout: 90_000 }); // PostgreSQL starts first
    await page.getByLabel(en.login.password, { exact: true }).fill(given("TN_TEST_PASSWORD"));
    await button(en.login.submit).click();
    await expect(page.getByRole("navigation")).toBeVisible();
  };
  try {
    await page.setViewportSize({ width: 1280, height: 720 });
    await logIn("officer.one");
    await goTo(page, en.nav.cases);
    await button(en.cases.create).first().click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel(en.cases.crimeNumber).fill("SYN-101/2026");
    await dialog.getByLabel(en.cases.incidentDate).fill("2026-03-12");
    await dialog.getByLabel(en.cases.station).fill("Synthetic Station");
    await dialog.getByLabel(en.cases.district).fill("Synthetic District");
    await dialog.getByRole("button", { name: en.cases.createSubmit }).click();
    await goTo(page, en.nav.evidence);
    await answerDialog(app, path.join(given("TN_TEST_DATA"), "CASE_A"));
    await button(en.evidence.choose).click();
    await page.getByRole("dialog").getByRole("button", { name: en.evidence.useFolder }).click();
    await expect(page.getByText(en.evidence.scanNew(6))).toBeVisible();
    const folder = path.join(given("TN_TEST_DATA"), "CASE_A");
    for (const name of readdirSync(folder)) { // calculated here a second time, by another program
      const sha256 = createHash("sha256").update(readFileSync(path.join(folder, name))).digest("hex");
      await expect(page.getByRole("row").filter({ hasText: name })).toContainText(sha256.slice(0, 12));
    }
    await page.getByLabel(en.evidence.selectAll).check();
    await button(en.evidence.confirm).click();
    await button(en.evidence.importReady(5)).click();
    await expect(page.getByRole("cell", { name: en.evidence.statuses.PROCESSED ?? "" })).toHaveCount(5, { timeout: 60_000 });
    await shot("evidence");

    await goTo(page, en.nav.ask);
    const asked: [string, string][] = [
      ["How many calls did 9000000201 have?", "108"],
      ["9000000201 யாரை அதிகம் அழைத்தார்?", "+919000000202"],
      ["9000000201 number yaarukku adhigama call pannirukku?", "+919000000202"],
      ["Show the calls of that phone", en.answers.NUMBER_MISSING ?? ""],
    ];
    for (const [n, [question, answer]] of asked.entries()) {
      await page.getByLabel(en.ask.label).fill(question);
      await expect(button(en.ask.submit)).toBeEnabled({ timeout: 180_000 });
      await page.keyboard.press("Enter");
      await expect(page.getByRole("article")).toHaveCount(n + 1, { timeout: 120_000 });
      await expect(page.getByRole("article").last()).toContainText(answer, { timeout: 120_000 });
      await shot(`answer-${n + 1}`);
    }

    // Another officer finds nothing of this case.
    await button(en.login.logout).click();
    await logIn("officer.two");
    await goTo(page, en.nav.cases);
    await expect(button(en.cases.create).first()).toBeVisible();
    await expect(page.getByText("SYN-101/2026")).toHaveCount(0);
    await shot("other-officer");
  } catch (error) {
    await shot("failed");
    throw error;
  } finally {
    await close();
  }
});
