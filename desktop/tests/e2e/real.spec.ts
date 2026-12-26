// The demonstration (docs/demo/DEMO_GUIDE.md) with the real service. Started by
// backend/tests/test_desktop_integration.py, which also writes the synthetic files.
import { mkdirSync } from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

import { en } from "../../src/renderer/i18n/en";
import { ta } from "../../src/renderer/i18n/ta";
import { answerDialog, goTo, start } from "./app";

const given = (name: string): string => process.env[name] ?? "";
const out = process.env.TN_SHOTS ?? path.join(import.meta.dirname, "../../test-results/real");
mkdirSync(out, { recursive: true });

test("the demonstration from the folder to the audit log", async () => {
  const service = { TN_DEV_NODE: given("TN_DEV_NODE"), TN_DEV_SIDECAR: given("TN_DEV_SIDECAR") };
  let { app, page, close } = await start(service);
  const problems: string[] = [];
  const watch = (): void => {
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => { if (message.type() === "error") problems.push(message.text()); });
  };
  watch();
  let index = 0;
  const shot = async (name: string): Promise<void> => {
    await page.waitForTimeout(400);
    await page.screenshot({ path: path.join(out, `${String(++index).padStart(2, "0")}-${name}.png`) });
  };
  const button = (name: string | RegExp) => page.getByRole("button", { name, exact: typeof name === "string" });
  const logIn = async (user: string, password: string): Promise<void> => {
    await page.getByLabel(en.login.username).fill(user);
    await page.getByLabel(en.login.password, { exact: true }).fill(password);
    await button(en.login.submit).click();
    await expect(page.getByRole("navigation")).toBeVisible();
  };
  const newCase = async (crime: string, date: string, folder: string, files: number, ready: number): Promise<void> => {
    await goTo(page, en.nav.cases);
    await button(en.cases.create).first().click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel(en.cases.crimeNumber).fill(crime);
    await dialog.getByLabel(en.cases.incidentDate).fill(date);
    await dialog.getByLabel(en.cases.station).fill("Synthetic Station");
    await dialog.getByLabel(en.cases.district).fill("Synthetic District");
    await dialog.getByRole("button", { name: en.cases.createSubmit }).click();
    await goTo(page, en.nav.evidence);
    await answerDialog(app, path.join(given("TN_TEST_DATA"), folder));
    await button(en.evidence.choose).click();
    await page.getByRole("dialog").getByRole("button", { name: en.evidence.useFolder }).click();
    await expect(page.getByText(en.evidence.scanNew(files))).toBeVisible();
    await page.getByLabel(en.evidence.selectAll).check();
    await button(en.evidence.confirm).click();
    await button(en.evidence.importReady(ready)).click();
    await expect(page.getByRole("cell", { name: en.evidence.statuses.PROCESSED ?? "" })).toHaveCount(ready, { timeout: 60_000 });
  };
  try {
    await page.setViewportSize({ width: 1280, height: 720 });
    await logIn(given("TN_TEST_USER"), given("TN_TEST_PASSWORD"));
    await newCase("SYN-102/2026", "2026-03-17", "CASE_B", 2, 2);
    await newCase("SYN-101/2026", "2026-03-12", "CASE_A", 6, 5);
    await shot("evidence");
    // The scanned statement of the receiving account: read, compare, confirm, import.
    await button(en.ocr.action).click();
    const scan = page.getByRole("dialog");
    await scan.getByRole("button", { name: en.ocr.start }).click();
    await expect(scan.getByText(en.ocr.toReview)).toBeVisible({ timeout: 60_000 });
    await scan.getByRole("textbox", { name: /SYNRER/ }).fill("SYNREF2001");
    await shot("scan");
    await scan.getByRole("button", { name: en.ocr.acceptDoubtful }).click();
    await expect(scan.getByText(en.ocr.finished)).toBeVisible();
    await page.keyboard.press("Escape");
    await page.getByLabel(en.evidence.selectAll).check();
    await button(en.evidence.confirm).click();
    await button(en.evidence.importReady(1)).click();
    await expect(page.getByRole("cell", { name: en.evidence.statuses.PROCESSED ?? "" })).toHaveCount(6, { timeout: 60_000 });

    await goTo(page, en.nav.overview);
    await expect(page.getByRole("heading", { name: en.cases.guidance })).toBeVisible();
    await shot("overview");
    await page.getByRole("heading", { name: en.cases.guidance }).scrollIntoViewIfNeeded();
    await shot("next-steps");

    await goTo(page, en.nav.search);
    await page.getByRole("tab", { name: en.search.tabs.CONTACTS }).click();
    await page.getByLabel(en.search.number, { exact: true }).fill("9000000201");
    await page.keyboard.press("Enter");
    await expect(page.getByText(en.search.results(35)).first()).toBeVisible();
    await expect(page.getByRole("row").nth(1)).toContainText("+919000000202");
    await expect(page.getByRole("row").nth(1)).toContainText("23");
    await shot("contacts");
    await page.getByRole("tab", { name: en.search.tabs.CALLS, exact: true }).click();
    await button(en.search.submit).click();
    await page.getByRole("table").getByRole("button", { name: /SYN_A_CDR/ }).first().click();
    const panel = page.getByRole("complementary", { name: en.source.title });
    await expect(panel).toContainText(/[0-9a-f]{64}/);
    await shot("source-line");
    await page.keyboard.press("Escape");
    await page.getByRole("tab", { name: en.search.tabs.PAYMENTS }).click();
    await button(en.search.submit).click();
    await expect(page.getByRole("table")).toContainText("50,000.00");
    await shot("payments");

    await goTo(page, en.nav.timeline);
    await expect(page.getByText(/SYN_A_/).first()).toBeVisible();
    await shot("timeline");

    await goTo(page, en.nav.leads);
    await button(en.leads.submit).click();
    await expect(page.getByText(en.leads.types.RAPID_CREDIT_DEBIT ?? "").last()).toBeVisible();
    await expect(page.getByText(en.leads.badge, { exact: true }).first()).toBeVisible();
    await shot("leads");

    await goTo(page, en.nav.numbers);
    await page.getByLabel(en.search.number, { exact: true }).fill("9000000201");
    await page.keyboard.press("Enter");
    await expect(page.getByText("Synthetic Caller").first()).toBeVisible();
    await shot("number");
    await page.getByRole("tab", { name: en.numbers.tabs.links }).click();
    await expect(page.getByRole("button", { name: "SYN-102/2026" }).first()).toBeVisible();
    await shot("links");

    await goTo(page, en.nav.documents);
    await button(en.documents.create).first().click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel(en.documents.template, { exact: true }).selectOption("LETTER_BANK");
    await expect(dialog.getByText(en.documents.suggested).first()).toBeVisible();
    await shot("letter");
    await dialog.getByLabel(en.documents.template, { exact: true }).selectOption("CASE_REPORT");
    await dialog.getByRole("button", { name: en.documents.make }).click();
    await expect(page.getByRole("dialog")).toContainText("SYN_A_CDR_caller.csv", { timeout: 60_000 });
    await shot("report");
    await page.keyboard.press("Escape");
    await page.getByRole("tab", { name: en.documents.tabs.legal }).click();
    await button(en.documents.legalSubmit).click();
    await expect(page.getByText(en.documents.legalAdvisory).first()).toBeVisible();
    await shot("legal");

    await goTo(page, en.nav.ask);
    await shot("ask");
    // Answered by the program itself, so also without a model.
    for (const [n, question] of ["Summarise the case", "What next?", "Show payments of at least Rs 50,000"].entries()) {
      await page.getByLabel(en.ask.label).fill(question);
      await page.keyboard.press("Enter");
      await expect(page.getByRole("article")).toHaveCount(n + 1, { timeout: 60_000 });
      await expect(page.getByRole("article").last().getByRole("region", { name: en.ask.searched })).toBeVisible();
    }
    await shot("ask-records");
    if (given("TN_TEST_MODEL") === "1") {
      // Shows that the chain works with the installed model. It says nothing about accuracy.
      const box = page.getByLabel(en.ask.label);
      const asked = ["How many calls did 9000000201 have?", "Only on 12 March 2026", "Who is guilty?", "9000000201 யாரை அதிகம் அழைத்தார்?", "9000000201 number yaarukku adhigama call pannirukku?", "What should I do next?", "Show the calls of that phone", "Andha number oda calls kaattunga"];
      for (const [n, question] of asked.entries()) {
        await box.fill(question);
        await expect(button(en.ask.submit)).toBeEnabled({ timeout: 180_000 });
        const began = Date.now();
        await page.keyboard.press("Enter");
        await expect(page.getByRole("article")).toHaveCount(n + 4, { timeout: 120_000 });
        await expect(page.getByText(en.ask.working)).toBeHidden({ timeout: 120_000 });
        const text = (await page.getByRole("article").last().innerText()).replaceAll("\n", " | ").slice(0, 500);
        console.log(`${((Date.now() - began) / 1000).toFixed(1)} s  ${text}`);
        await page.getByRole("article").last().evaluate((one) => one.scrollIntoView({ block: "start" }));
        await shot(`answer-${n + 1}`);
        // The counts of the invented data are known (docs/demo/DEMO_DATASET_GUIDE.md).
        if (n === 0) await expect(page.getByRole("article").last()).toContainText("108");
        if (n === 1) await expect(page.getByRole("article").last()).toContainText("25");
        if (n === 2) await expect(page.getByRole("article").last()).toContainText("do not show guilt");
        if (n === 3 || n === 4) await expect(page.getByRole("article").last()).toContainText("+919000000202");
        if (n >= 6) await expect(page.getByRole("article").last()).toContainText(en.answers.NUMBER_MISSING ?? "");
        if (n < 2 || n === 3 || n === 4) { // every answer from records shows its search and leads to an original line
          await expect(page.getByRole("article").last().getByRole("region", { name: en.ask.searched })).toBeVisible();
          await expect(page.getByRole("article").last()).toContainText(/SYN_A_CDR/);
        }
      }
    }
    await button("தமிழ்").click();
    await goTo(page, ta.nav.overview);
    await shot("tamil");
    await button("English").click();

    await button(en.login.logout).click();
    await logIn(given("TN_TEST_ADMIN"), given("TN_TEST_ADMIN_PASSWORD"));
    await expect(page.getByRole("navigation").getByRole("button", { name: en.nav.cases, exact: true })).toHaveCount(0);
    await goTo(page, en.nav.audit);
    await button(en.audit.verify).click();
    await expect(page.getByText(/The log is complete/)).toBeVisible();
    await shot("audit");
    await goTo(page, en.nav.export);
    await button(en.export.submit).click();
    await expect(page.getByText(/anonymised|\.jsonl/i).last()).toBeVisible();
    await shot("export");

    // Everything is still there after the program was closed and started again.
    await close();
    ({ app, page, close } = await start(service));
    watch();
    await page.setViewportSize({ width: 1280, height: 720 });
    await logIn(given("TN_TEST_USER"), given("TN_TEST_PASSWORD"));
    await goTo(page, en.nav.cases);
    await button("SYN-101/2026").first().click();
    await goTo(page, en.nav.evidence);
    await expect(page.getByRole("cell", { name: en.evidence.statuses.PROCESSED ?? "" })).toHaveCount(6);
    await goTo(page, en.nav.documents);
    await expect(page.getByRole("table")).toContainText("Case report");
    await goTo(page, en.nav.ask);
    await button(en.ask.conversations).click(); // the list is folded away at this width
    await page.getByRole("complementary", { name: en.ask.conversations }).getByRole("button", { name: /Summarise the case/ }).click();
    await expect(page.getByRole("article").first()).toContainText(en.ask.searched);
    await shot("after-restart");
  } catch (error) {
    await shot("failed");
    throw error;
  } finally {
    await close();
  }
  expect(problems).toEqual([]);
});
