import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { en } from "../../src/renderer/i18n/en";
import { ta } from "../../src/renderer/i18n/ta";
import { answerDialog, goTo, logIn, openCase, PASSWORD, start, type Running } from "./app";

let running: Running;
let page: Page;
const problems: string[] = [];
async function open(env?: Record<string, string>): Promise<void> {
  running = await start(env);
  page = running.page;
  problems.length = 0;
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
}
test.afterEach(async () => {
  await running.close();
  expect(problems).toEqual([]);
});
const button = (name: string | RegExp) => page.getByRole("button", { name, exact: typeof name === "string" });

test("log in, lock, unlock and log out", async () => {
  await open();
  await page.getByLabel(en.login.username).fill("kavitha.test");
  await page.getByLabel(en.login.password, { exact: true }).fill("wrong password!");
  await button(en.login.submit).click();
  await expect(page.getByRole("alert")).toContainText(en.errors.invalid_credentials ?? "");
  await logIn(page);
  await expect(page.getByRole("heading", { name: en.dashboard.title })).toBeVisible();
  await button(en.login.lock).click();
  await expect(page.getByText(en.login.lockedTitle)).toBeVisible();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await expect(page.getByText(en.login.lockedTitle)).toBeVisible();
  await expect(page.getByRole("heading", { name: en.dashboard.title })).toBeHidden();
  await page.getByLabel(en.login.password, { exact: true }).fill(PASSWORD);
  await button(en.login.unlock).click();
  await expect(page.getByRole("heading", { name: en.dashboard.title })).toBeVisible();
  await button(en.login.logout).click();
  await expect(page.getByLabel(en.login.username)).toBeVisible();
});

test("a temporary password has to be changed first", async () => {
  await open();
  await page.getByLabel(en.login.username).fill("new.test");
  await page.getByLabel(en.login.password, { exact: true }).fill(PASSWORD);
  await button(en.login.submit).click();
  await expect(page.getByRole("heading", { name: en.login.changeTitle })).toBeVisible();
  await expect(page.getByRole("navigation")).toHaveCount(0);
  await page.getByLabel(en.login.current).fill(PASSWORD);
  await page.getByLabel(en.login.next, { exact: true }).fill("another synthetic one");
  await page.getByLabel(en.login.repeat).fill("another synthetic one");
  await button(en.login.changeSubmit).click();
  await expect(page.getByText(en.dashboard.noCases)).toBeVisible();
});

test("a new case, from its folder to a source line", async () => {
  const folder = mkdtempSync(path.join(tmpdir(), "tn-synthetic-"));
  await open({ TN_MOCK_IMPORT: "300" });
  await logIn(page);
  await goTo(page, en.nav.cases);
  await button(en.cases.create).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel(en.cases.crimeNumber).fill("SYN 077/2026");
  await dialog.getByLabel(en.cases.incidentDate).fill("2026-12-01");
  await dialog.getByLabel(en.cases.station).fill("Test Station");
  await dialog.getByLabel(en.cases.district).fill("Salem");
  await dialog.getByRole("button", { name: en.cases.createSubmit }).click();
  await expect(page.getByText("SYN 077/2026").first()).toBeVisible();
  await goTo(page, en.nav.evidence);
  await answerDialog(running.app, folder);
  await button(en.evidence.choose).click();
  await page.getByRole("dialog").getByRole("button", { name: en.evidence.useFolder }).click();
  await expect(page.getByText(en.evidence.scanNew(3))).toBeVisible();
  await page.getByLabel(en.evidence.selectAll).check();
  await button(en.evidence.confirm).click();
  await button(en.evidence.importReady(2)).click();
  await expect(page.getByRole("cell", { name: en.evidence.statuses.PROCESSED ?? "" })).toHaveCount(2);
  rmSync(folder, { recursive: true, force: true });
});

test("the menu never leads to the case that was open before", async () => {
  await open({ TN_MOCK_CASE: "1500" });
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.cases);
  await button("SYN 009/2026").first().click();
  await goTo(page, en.nav.evidence); // while the other case is still loading
  await expect(page.getByText("statement_000555666777.csv")).toBeVisible();
});

test("the files are searched, sorted, and never confirmed while hidden", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.evidence);
  const names = page.getByRole("row").getByRole("button", { name: /\.(csv|xlsx|pdf|txt|png)$/ });
  const all = await names.count();
  await page.getByLabel(en.evidence.selectAll).check();
  await expect(button(en.evidence.confirm)).toBeEnabled();
  await page.getByLabel(en.evidence.search).fill("march operator");
  await expect(button(en.evidence.confirm)).toBeDisabled(); // the selection went with the list
  expect(await names.count()).toBeLessThan(all);
  await page.getByLabel(en.evidence.search).fill("no such file");
  await expect(page.getByText(en.evidence.noMatch)).toBeVisible();
  await page.getByLabel(en.evidence.search).fill("");
  await button(en.evidence.name).click();
  await expect(page.getByRole("columnheader", { name: en.evidence.name })).toHaveAttribute("aria-sort", "ascending");
  const sorted = await names.allTextContents();
  expect(sorted).toEqual([...sorted].sort((a, b) => a.localeCompare(b, "en", { numeric: true, sensitivity: "base" })));
});

test("a finished import is announced on another screen, with the way to it", async () => {
  await open({ TN_MOCK_IMPORT: "2500" });
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.evidence);
  await button(en.evidence.importReady(1)).click();
  await goTo(page, en.nav.timeline);
  const news = page.getByRole("status").filter({ hasText: /import/i });
  await expect(news).toBeVisible();
  await news.getByRole("button", { name: en.nav.evidence }).click();
  await expect(page.getByRole("heading", { name: en.evidence.title, exact: true })).toBeVisible();
});

test("motion stops for people who asked for less, and stays short for the others", async () => {
  await open();
  await logIn(page);
  const longest = (): Promise<number> => page.evaluate(() => Math.max(...[...document.querySelectorAll("*")].map((one) => {
    const style = getComputedStyle(one);
    // The turning circle repeats for as long as something runs; it has no end to wait for.
    const animation = style.animationIterationCount === "infinite" ? "0s" : style.animationDuration;
    return Math.max(...`${style.transitionDuration}, ${animation}`.split(", ").map(parseFloat));
  })));
  expect(await longest()).toBeLessThanOrEqual(0.2);
  expect(await longest()).toBeGreaterThan(0.05);
  await page.emulateMedia({ reducedMotion: "reduce" });
  expect(await longest()).toBeLessThan(0.001);
});

test("every control of the case pages can be reached and seen with the Tab key", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await page.locator("body").focus();
  const seen = new Set<string>();
  const wanted = [en.nav.dashboard, en.nav.evidence, en.nav.settings];
  for (let at = 0; at < 100 && !wanted.every((name) => seen.has(name)); at += 1) {
    await page.keyboard.press("Tab");
    const one = await page.evaluate(() => {
      const now = document.activeElement as HTMLElement;
      const style = getComputedStyle(now);
      return { name: now.innerText || now.getAttribute("aria-label") || now.tagName, body: now === document.body, ring: `${style.outlineStyle} ${style.outlineWidth} at ${devicePixelRatio}` };
    });
    if (one.body) continue;
    // 2 px in the style sheet; the browser rounds it down to whole points of the screen.
    expect(one.ring, one.name).toMatch(/^solid (2|1\.[5-9]\d*)px/);
    seen.add(one.name);
  }
  for (const name of wanted) expect([...seen]).toContain(name);
});

test("the keyboard opens the pages and locks, but not behind a window", async () => {
  await open();
  await logIn(page);
  await page.keyboard.press("Alt+2"); // no case is open yet
  await expect(page.getByRole("heading", { name: en.dashboard.title })).toBeVisible();
  await openCase(page);
  await page.keyboard.press("Alt+2");
  await expect(page.getByRole("navigation").getByRole("button", { name: en.nav.evidence, exact: true })).toHaveAttribute("aria-current", "page");
  await page.keyboard.press("Control+2");
  await expect(button(en.cases.create)).toBeVisible();
  await button(en.cases.create).click();
  await page.keyboard.press("Control+1");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Control+l");
  await expect(page.getByText(en.login.lockedTitle)).toBeVisible();
  await page.keyboard.press("Control+1");
  await expect(page.getByRole("heading", { name: en.dashboard.title })).toBeHidden();
});

test("an earlier version is only replaced after a question", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.evidence);
  await page.getByRole("row", { name: /62 044|61 KB/ }).first().getByRole("button", { name: en.evidence.import, exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText(en.evidence.replaceText);
  await button(en.evidence.replace).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("search, and open the original line with the keyboard", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.search);
  await page.getByRole("tab", { name: en.search.tabs.CONTACTS }).click();
  await button(en.search.submit).click();
  await expect(page.getByText(en.search.errors.required)).toBeVisible();
  await page.getByLabel(en.search.number, { exact: true }).fill("90000 00101");
  await page.keyboard.press("Enter");
  await expect(page.getByText(en.search.results(6)).first()).toBeVisible();
  await button(/^Show calls: /).first().click();
  const chip = button(/^Show the original: /).first();
  await chip.focus();
  await page.keyboard.press("Enter");
  const panel = page.getByRole("complementary", { name: en.source.title });
  await expect(panel).toContainText("cdr_9000000101_march.csv");
  await expect(panel).toContainText("Calling No");
  await expect(panel).toContainText(/[0-9a-f]{64}/);
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
});

test("ask, follow up, correct the search, and be refused", async () => {
  await open({ TN_MOCK_DELAY: "400" });
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.ask);
  const box = page.getByLabel(en.ask.label);
  const ask = async (question: string): Promise<void> => {
    await box.fill(question);
    await page.keyboard.press("Enter");
    await expect(page.getByText(en.ask.working)).toBeVisible();
    await expect(page.getByText(en.ask.working)).toBeHidden();
  };
  await ask("Who called 90000 00101 most often?");
  const answers = page.getByRole("article");
  await expect(answers.last()).toContainText("Numbers in contact, counted from calls made or received by +919000000101");
  await expect(answers.last().getByText(en.ask.statuses.VERIFIED ?? "").first()).toBeVisible();
  await expect(answers.last().getByText(en.ask.statuses.PARTIALLY_SUPPORTED ?? "")).toBeVisible();
  await ask("Only on 4 March");
  await expect(answers.last()).toContainText(en.ask.carried("telephone number"));
  await expect(answers.last()).toContainText("on 4 Mar 2026");
  await ask("Who is guilty?");
  await expect(answers.last()).toContainText(en.answers.GUILT_OR_INTENT ?? "");
  await ask("How much money left the bank account?");
  await expect(answers.last().getByRole("button", { name: en.ask.views.PAYMENTS })).toBeVisible();
  await ask("What next?");
  await expect(answers.last().getByRole("region", { name: en.ask.searched })).toContainText("Suggested next steps");
  await answers.last().getByRole("button", { name: /^Show the original: / }).first().click();
  await expect(page.getByRole("complementary", { name: en.source.title })).toContainText(/[0-9a-f]{64}/);
  await page.keyboard.press("Escape");
  await answers.nth(1).getByRole("button", { name: en.ask.correct }).click();
  await expect(page.getByLabel(en.search.number, { exact: true })).toHaveValue("+919000000101");
  await expect(page.getByLabel(en.search.from, { exact: true })).toHaveValue("2026-03-04");
});

test("a question shows the steps that the engine reports", async () => {
  await open({ TN_MOCK_DELAY: "4000" });
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.ask);
  await page.getByRole("button", { name: en.ask.suggested[1] ?? "", exact: true }).click();
  await expect(page.getByText(en.progress.question.UNDERSTANDING ?? "")).toBeVisible();
  await expect(page.getByText(en.progress.question.CHECKING ?? "")).toBeHidden(); // not promised in advance
  await expect(page.getByText(en.progress.question.CHECKING ?? "")).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(1);
});

test("a question can be stopped, and stays in the box", async () => {
  await open({ TN_MOCK_DELAY: "10000" });
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.ask);
  await page.getByLabel(en.ask.label).fill("Summarise the case");
  await button(en.ask.submit).click();
  await button(en.ask.stop).click();
  await expect(page.getByText(en.ask.stopped)).toBeVisible({ timeout: 8000 });
  await expect(page.getByRole("article")).toHaveCount(0);
  await expect(page.getByLabel(en.ask.label)).toHaveValue("Summarise the case");
  problems.length = 0;
});

test("the administrator selects the model, and only a downloaded one", async () => {
  await open();
  await logIn(page, "admin.test");
  await goTo(page, en.users.title);
  const list = page.getByRole("list", { name: en.settings.models });
  await expect(list.getByRole("button", { name: `${en.settings.useModel}: Synthetic absent` })).toBeDisabled();
  await list.getByRole("button", { name: `${en.settings.useModel}: Synthetic large` }).click();
  await expect(list.getByRole("listitem").filter({ hasText: "Synthetic large" })).toContainText(en.settings.inUse);
});

test("a request for a letter opens the form, filled in", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.ask);
  await page.getByLabel(en.ask.label).fill("Generate notice to Airtel for 90000 00101");
  await page.keyboard.press("Enter");
  await button(en.ask.fillIn).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("To (name and address)")).toHaveValue(/Bharti Airtel/);
  await expect(dialog.getByLabel("Mobile numbers")).toHaveValue("+919000000101");
  await expect(dialog.getByLabel("Legal basis (typed by the officer)")).toHaveValue("");
});

test("a scan is read, compared with its picture, and handed on for import", async () => {
  await open({ TN_MOCK_OCR: "6000" }); // each step is on screen for longer than the test looks away
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.evidence);
  await button(en.ocr.action).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: en.ocr.start }).click();
  await expect(dialog.getByText("1 of 2 pages (50%)")).toBeVisible();
  await expect(dialog.getByText(en.ocr.toReview)).toBeVisible();
  await expect(dialog.getByLabel(en.ocr.doubtfulText("ATM 1CASH", 94))).toBeFocused();
  await expect(dialog.getByText(en.ocr.lines(1, 5))).toBeVisible();
  await expect(dialog.getByRole("img", { name: en.ocr.pictureOf(1) })).toBeVisible();
  await dialog.getByLabel(en.ocr.doubtfulText("SYNRER F2001", 94.8)).fill("SYNREF2001");
  // Turning the page and Escape do not lose what was typed.
  await dialog.getByRole("button", { name: en.common.next }).click();
  await dialog.getByRole("button", { name: en.common.previous }).click();
  await expect(dialog.getByText(en.ocr.unsaved)).toBeVisible();
  await page.keyboard.press("Escape");
  await button(en.common.keep).click();
  await expect(dialog.getByLabel(en.ocr.doubtfulText("SYNRER F2001", 94.8))).toHaveValue("SYNREF2001");
  await dialog.getByRole("button", { name: en.ocr.acceptDoubtful }).click();
  await expect(dialog.getByText(en.ocr.finished)).toBeVisible();
  await dialog.getByRole("contentinfo").or(dialog).getByRole("button", { name: en.common.close }).last().click();
  await expect(page.getByRole("row", { name: /complaint_scan/ })).toContainText(en.evidence.statuses.REGISTERED ?? "");
});

test("a page that cannot be read is only left out on purpose", async () => {
  await open({ TN_MOCK_OCR_FAIL: "1", TN_MOCK_OCR: "6000" });
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.evidence);
  await button(en.ocr.action).click();
  const dialog = page.getByRole("dialog").first();
  await dialog.getByRole("button", { name: en.ocr.start }).click();
  await page.keyboard.press("Escape"); // reading goes on, and stays visible
  await expect(page.getByRole("contentinfo")).toContainText(en.status.reading);
  await expect(page.getByRole("row", { name: /complaint_scan/ })).toContainText("Text is being read, page 2 of 2");
  await button(en.ocr.action).click();
  await dialog.getByRole("button", { name: en.ocr.acceptDoubtful }).click();
  await dialog.getByRole("button", { name: en.ocr.leaveOut(2) }).click();
  await page.getByRole("dialog").last().getByRole("button", { name: en.ocr.leaveOut(2) }).click();
  await expect(dialog.getByText(en.ocr.finished)).toBeVisible();
  await expect(dialog.getByText(en.ocr.leftOut)).toBeVisible();
});

test("a bar of the timeline shows only its days, also with the keyboard", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.timeline);
  const chart = button(en.timeline.chart.day);
  await chart.focus();
  await page.keyboard.press("End");
  await page.keyboard.press("Enter");
  await expect(button(en.timeline.wholePeriod)).toBeVisible();
  const from = await page.getByLabel(en.search.from, { exact: true }).inputValue();
  expect(from).toMatch(/^2026-03-/);
  await expect(page.getByLabel(en.search.to, { exact: true })).toHaveValue(from);
  await button(en.timeline.wholePeriod).click();
  await expect(page.getByLabel(en.search.from, { exact: true })).toHaveValue("");
});

test("without a model the forms are offered, and record questions still work", async () => {
  await open({ TN_MOCK_MODEL: "MODEL_MISSING" });
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.ask);
  await expect(page.getByText(en.ask.unavailable)).toBeVisible();
  await expect(page.getByRole("contentinfo")).toContainText(en.status.assistantStates.MODEL_MISSING ?? "");
  await page.getByLabel(en.ask.label).fill("Summarise the case");
  await button(en.ask.submit).click();
  await expect(page.getByRole("article")).toHaveCount(1);
  await page.getByLabel(en.ask.label).fill("Who called 90000 00101 most often?");
  await button(en.ask.submit).click();
  await expect(page.getByText(en.errors.ai_unavailable ?? "")).toBeVisible();
  problems.length = 0;
  await button(en.ask.useForms).first().click();
  await expect(page.getByRole("heading", { name: en.search.title })).toBeVisible();
});

test("timeline, leads, links and the legal list on request", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.timeline);
  for (const kind of ["CALL", "SMS", "SESSION"] as const) await page.getByLabel(en.timeline.kinds[kind]).uncheck();
  await button(en.timeline.apply).click();
  await expect(page.getByText(en.common.noTime).first()).toBeVisible();
  await expect(page.getByText("00:00:00")).toHaveCount(0);
  await expect(page.getByText("₹99,500.00")).toBeVisible();
  await goTo(page, en.nav.leads);
  await button(en.leads.submit).click();
  await expect(page.getByText(en.leads.badge, { exact: true })).toHaveCount(3);
  await expect(page.getByText(en.leads.check, { exact: false })).toHaveCount(3);
  await goTo(page, en.nav.numbers);
  await page.getByRole("tab", { name: en.numbers.tabs.links }).click();
  await expect(page.getByRole("button", { name: "SYN 009/2026" })).toHaveCount(2);
  await goTo(page, en.nav.documents);
  await page.getByRole("tab", { name: en.documents.tabs.legal }).click();
  await expect(page.getByText("Synthetic Example Act", { exact: false })).toHaveCount(0);
  await button(en.documents.legalSubmit).click();
  await expect(page.getByText(en.documents.legalAdvisory).first()).toBeVisible();
});

test("a letter with a suggestion, its preview and its review", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.documents);
  await button(en.documents.create).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel(en.documents.template, { exact: true }).selectOption("LETTER_BANK");
  await expect(dialog.getByLabel("Account numbers")).toHaveValue("000555666777");
  await expect(dialog.getByText(en.documents.suggested).first()).toBeVisible();
  await dialog.getByRole("button", { name: en.documents.make }).click();
  await expect(dialog.getByText(en.documents.missing)).toBeVisible();
  for (const label of ["To (name and address)", "Records requested", "Legal basis (typed by the officer)", "Reply needed by", "Officer's designation"]) {
    await dialog.getByLabel(label).fill("Synthetic text");
  }
  await dialog.getByRole("button", { name: en.documents.make }).click();
  await expect(page.getByRole("dialog")).toContainText("Request for records in crime number SYN 014/2026");
  await expect(page.getByRole("dialog")).toContainText(en.documents.draft);
  await button(en.documents.review).click();
  await page.getByRole("dialog").last().getByRole("button", { name: en.documents.review }).click();
  await expect(page.getByRole("dialog").getByText(en.documents.reviewed)).toBeVisible();
});

test("the language changes at once and case data stays as it is", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await button("தமிழ்").click();
  await expect(page.getByRole("heading", { name: ta.cases.guidance })).toBeVisible();
  await expect(page.getByText("SYN 014/2026").first()).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "ta");
  await button("English").click();
  await expect(page.getByRole("heading", { name: en.cases.guidance })).toBeVisible();
});

test("the engine stops, and starts again on request", async () => {
  await open();
  await logIn(page);
  await openCase(page);
  await goTo(page, en.nav.ask);
  await page.getByLabel(en.ask.label).fill("/crash");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: en.engine.crashed })).toBeVisible();
  await button(en.engine.restart).click();
  await expect(page.getByLabel(en.login.username)).toBeVisible();
  problems.length = 0;
});

test("a start-up problem is explained", async () => {
  await open({ TN_MOCK_EXIT: "4" });
  await expect(page.getByText(en.engine.problems.ALREADY_RUNNING)).toBeVisible();
});

test("a missing database is explained with its commands", async () => {
  const empty = mkdtempSync(path.join(tmpdir(), "tn-no-database-"));
  await open({ TN_MOCK_EXIT: "3", LOCALAPPDATA: empty });
  await expect(page.getByRole("heading", { name: en.engine.setupTitle })).toBeVisible();
  await expect(page.getByText(/--admin first-run$/)).toBeVisible();
  await expect(page.getByText(/--admin create-admin$/)).toBeVisible();
  rmSync(empty, { recursive: true, force: true, maxRetries: 5 });
});

test("an administrator manages users and the log, and sees no case", async () => {
  await open();
  await logIn(page, "admin.test");
  await expect(page.getByRole("navigation").getByRole("button", { name: en.nav.cases, exact: true })).toHaveCount(0);
  await goTo(page, en.nav.audit);
  await button(en.audit.verify).click();
  await expect(page.getByText(/The log is complete/)).toBeVisible();
  await page.getByLabel(en.audit.outcome, { exact: true }).selectOption("DENIED");
  await expect(page.getByRole("table").getByText(en.outcomes.DENIED ?? "").first()).toBeVisible();
  await goTo(page, en.nav.export);
  await button(en.export.submit).click();
  await expect(page.getByText("PHONE-1f0c9a2b7d3e4f50")).toBeVisible();
});

test("the page is closed off", async () => {
  await open();
  const seen = await page.evaluate(async () => ({
    node: typeof (globalThis as Record<string, unknown>).require + typeof (globalThis as Record<string, unknown>).process,
    bridge: Object.keys(window.app).sort(),
    network: await fetch("http://127.0.0.1:9/").then(() => "open", () => "blocked"),
    popup: window.open("about:blank") === null,
    foreign: await window.app.request({ method: "GET", path: "/openapi.json" }),
  }));
  expect(seen.node).toBe("undefinedundefined");
  expect(seen.network).toBe("blocked");
  expect(seen.popup).toBe(true);
  expect(seen.foreign).toMatchObject({ ok: false, code: "request_not_allowed" });
  expect(JSON.stringify(seen.bridge)).not.toMatch(/token|ipc/i);
  const preferences = await running.app.evaluate(({ BrowserWindow }) => {
    const [window] = BrowserWindow.getAllWindows();
    return (window?.webContents as unknown as { getLastWebPreferences(): Record<string, unknown> }).getLastWebPreferences();
  });
  expect(preferences).toMatchObject({ contextIsolation: true, sandbox: true, nodeIntegration: false, webSecurity: true });
  problems.length = 0; // the refused request above is reported by the browser
});
