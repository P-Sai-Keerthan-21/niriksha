// Pictures of every screen in both languages, to be looked at by a person. Also finds texts
// that are cut off, pages that scroll sideways, and controls that a screen reader cannot name.
import { mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { en } from "../../src/renderer/i18n/en";
import { ta } from "../../src/renderer/i18n/ta";
import { logIn, openCase, PASSWORD, start } from "./app";

const out = process.env.TN_SHOTS ?? path.join(import.meta.dirname, "../../test-results/shots");
mkdirSync(out, { recursive: true });

const RUNS = [
  { name: "en-1280", language: "en", width: 1280, height: 720, theme: "light" },
  { name: "ta-1280", language: "ta", width: 1280, height: 720, theme: "light" },
  { name: "en-1920", language: "en", width: 1920, height: 1080, theme: "light" },
  { name: "ta-1920", language: "ta", width: 1920, height: 1080, theme: "light" },
  { name: "en-dark", language: "en", width: 1280, height: 720, theme: "dark" },
  { name: "ta-150", language: "ta", width: 853, height: 480, theme: "light" }, // 1280x720 at 150%
] as const;

/** What does not fit: the page itself, or a text in a box that hides the rest. */
const tooWide = (page: Page): Promise<string[]> => page.evaluate(() => {
  const found: string[] = [];
  const root = document.documentElement;
  if (root.scrollWidth > root.clientWidth) found.push("page");
  for (const one of document.querySelectorAll<HTMLElement>("main *, header *, dialog *")) {
    const style = getComputedStyle(one);
    if (one.clientWidth === 0 || one.classList.contains("sr-only") || style.webkitLineClamp !== "none") continue;
    if (one.scrollWidth > one.clientWidth + 1 && style.overflowX === "hidden") found.push(`${one.tagName} ${one.innerText.slice(0, 60)}`);
    if (one.tagName === "BUTTON" && one.scrollWidth > one.clientWidth + 1) found.push(`BUTTON ${one.innerText.slice(0, 60)}`);
  }
  for (const one of document.querySelectorAll<HTMLElement>("section dd > *, section dt")) {
    const panel = one.closest("section");
    if (panel && one.getBoundingClientRect().right > panel.getBoundingClientRect().right) found.push(`PANEL ${one.innerText.slice(0, 60)}`);
  }
  return found;
});

/** Controls and pictures without a name, ids used twice, headings that skip a level. */
const unnamed = (page: Page): Promise<string[]> => page.evaluate(() => {
  const found: string[] = [];
  const root = document.querySelector("dialog[open]") ?? document;
  const named = (one: Element): boolean => {
    const by = (one.getAttribute("aria-labelledby") ?? "").split(" ").map((id) => document.getElementById(id)?.textContent ?? "").join("");
    const labels = "labels" in one ? [...((one as HTMLInputElement).labels ?? [])].map((label) => label.textContent).join("") : "";
    return [one.getAttribute("aria-label"), by, labels, one.tagName === "BUTTON" || one.tagName === "A" ? one.textContent : ""].some((text) => (text ?? "").trim() !== "");
  };
  for (const one of root.querySelectorAll("button, a[href], input:not([type=hidden]), select, textarea, dialog, nav, [role=tabpanel]")) {
    if (one.getClientRects().length > 0 && !named(one)) found.push(`no name: ${one.outerHTML.slice(0, 90)}`);
  }
  for (const one of root.querySelectorAll("img:not([alt])")) found.push(`no text: ${one.outerHTML.slice(0, 90)}`);
  const ids = [...document.querySelectorAll("[id]")].map((one) => one.id);
  for (const id of new Set(ids.filter((id, at) => ids.indexOf(id) !== at))) found.push(`id twice: ${id}`);
  let last = 0;
  for (const one of document.querySelectorAll("main h1, main h2, main h3, main h4")) {
    const level = Number(one.tagName.slice(1));
    if (level > last + 1) found.push(`heading skips to ${level}: ${one.textContent.slice(0, 40)}`);
    last = level;
  }
  return found;
});

for (const run of RUNS) {
  test(run.name, async () => {
    const t = run.language === "ta" ? ta : en;
    const { app, page, close } = await start();
    const problems: string[] = [];
    let index = 0;
    const shot = async (name: string): Promise<void> => {
      await expect(page.getByText(t.states.loading, { exact: true })).toHaveCount(0);
      await page.waitForTimeout(80);
      index += 1;
      for (const one of [...await tooWide(page), ...await unnamed(page)]) problems.push(`${name}: ${one}`);
      await page.screenshot({ path: path.join(out, `${run.name}-${String(index).padStart(2, "0")}-${name}.png`) });
    };
    const button = (name: string | RegExp, exact = true) => page.getByRole("button", { name, exact: exact && typeof name === "string" });
    const go = (name: string): Promise<void> => page.getByRole("navigation").getByRole("button", { name, exact: true }).click();
    try {
      await page.setViewportSize({ width: run.width, height: run.height });
      await page.evaluate((theme) => window.app.savePreferences({ language: "en", theme }), run.theme);
      await page.reload();
      await logIn(page);
      await openCase(page);
      if (run.language === "ta") await button("தமிழ்").click();
      await shot("case");
      await page.getByRole("heading", { name: t.cases.guidance }).scrollIntoViewIfNeeded();
      await shot("case-steps");
      await go(t.nav.evidence);
      await shot("evidence");
      await page.getByRole("row").nth(2).getByRole("button").first().click();
      await shot("evidence-details");
      await page.keyboard.press("Escape");
      await go(t.nav.search);
      await page.getByRole("tab", { name: t.search.tabs.CONTACTS }).click();
      await page.getByLabel(t.search.number, { exact: true }).fill("9000000101");
      await page.keyboard.press("Enter");
      await expect(page.getByText(t.search.results(6)).first()).toBeVisible();
      await shot("contacts");
      await page.getByRole("tab", { name: t.search.tabs.CALLS, exact: true }).click();
      await button(t.search.submit).click();
      await expect(page.getByRole("table")).toBeVisible();
      await page.getByRole("table").getByRole("button", { name: /cdr_/ }).first().click();
      await shot("calls-source");
      await page.keyboard.press("Escape");
      await page.getByRole("tab", { name: t.search.tabs.IMPORT_QUALITY }).click();
      await shot("quality");
      await page.getByRole("tab", { name: t.search.tabs.PAYMENTS }).click();
      await button(t.search.submit).click();
      await expect(page.getByRole("table")).toBeVisible();
      await shot("payments");
      await go(t.nav.ask);
      await shot("ask-empty");
      const box = page.getByLabel(t.ask.label);
      for (const [name, question] of run.language === "ta"
        ? [["ask-answer", "90000 00101 ஐ அதிகம் அழைத்தது யார்?"], ["ask-follow-up", "மார்ச் 4 மட்டும், சுமார்"], ["ask-refused", "குற்றவாளி யார்?"], ["ask-opens", "அடுத்த படி என்ன?"]]
        : [["ask-answer", "Who called 90000 00101 most often?"], ["ask-follow-up", "Only around 4 March"], ["ask-refused", "Who is guilty?"], ["ask-opens", "What is the next step?"]]) {
        await box.fill(question ?? "");
        const before = await page.getByRole("article").count();
        await page.keyboard.press("Enter");
        await expect(page.getByRole("article")).toHaveCount(before + 1);
        await page.getByRole("article").last().scrollIntoViewIfNeeded();
        await page.getByRole("article").last().evaluate((one) => one.scrollIntoView({ block: "start" }));
        await shot(name ?? "");
      }
      await box.fill(run.language === "ta" ? "பரிவர்த்தனைகளைக் காட்டு" : "Show payments of at least Rs 50,000");
      await page.keyboard.press("Enter");
      await expect(page.getByRole("article").last()).toContainText(t.ask.searched);
      await page.getByRole("article").last().evaluate((one) => one.scrollIntoView({ block: "start" }));
      await shot("ask-records");
      await go(t.nav.timeline);
      await expect(button(t.timeline.chart.day)).toBeVisible();
      await shot("timeline");
      await go(t.nav.evidence);
      await button(t.ocr.action).click();
      await shot("scan-before");
      await page.getByRole("dialog").getByRole("button", { name: t.ocr.start }).click();
      await expect(page.getByRole("dialog").getByRole("img")).toBeVisible();
      await shot("scan-review");
      await page.keyboard.press("Escape");
      await go(t.nav.numbers);
      await page.getByLabel(t.search.number, { exact: true }).fill("9000000107");
      await page.keyboard.press("Enter");
      await expect(page.getByRole("heading", { name: t.numbers.subscriber })).toBeVisible();
      await shot("number");
      await page.getByRole("tab", { name: t.numbers.tabs.links }).click();
      await shot("links");
      await go(t.nav.leads);
      await page.getByText(t.leads.rules, { exact: true }).click();
      await shot("leads-rules");
      await page.getByText(t.leads.rules, { exact: true }).click();
      await button(t.leads.submit).click();
      await expect(page.getByText(t.leads.badge, { exact: true })).toHaveCount(3);
      await shot("leads");
      await go(t.nav.documents);
      await button(t.documents.create).first().click();
      const dialog = page.getByRole("dialog");
      await dialog.getByLabel(t.documents.template, { exact: true }).selectOption("LETTER_TELECOM");
      await shot("document-new");
      await dialog.getByLabel(t.documents.template, { exact: true }).selectOption("CASE_REPORT");
      await button(t.documents.make).click();
      await expect(page.getByRole("article").getByText("CASE REPORT")).toBeVisible();
      await shot("document-read");
      await page.keyboard.press("Escape");
      await shot("documents");
      await button(t.documents.addTemplate).click();
      await shot("template-new");
      await page.keyboard.press("Escape");
      await page.getByRole("tab", { name: t.documents.tabs.legal }).click();
      await button(t.documents.legalSubmit).click();
      await expect(page.getByText(t.documents.legalFacts).first()).toBeVisible();
      await shot("legal");
      await go(t.nav.cases);
      await shot("cases");
      await button(t.cases.create).first().click();
      await shot("case-new");
      await page.keyboard.press("Escape");
      await go(t.nav.dashboard);
      await shot("dashboard");
      await go(t.nav.settings);
      await shot("settings");
      await button(t.login.lock).click();
      await expect(page.getByText(t.login.lockedTitle)).toBeVisible();
      await shot("locked");
      await page.getByLabel(t.login.password, { exact: true }).fill(PASSWORD);
      await button(t.login.unlock).click();
      await button(t.login.logout).click();
      await expect(page.getByLabel(t.login.username)).toBeVisible();
      await shot("login");
      await page.getByLabel(t.login.username).fill("admin.test");
      await page.getByLabel(t.login.password, { exact: true }).fill(PASSWORD);
      await button(t.login.submit).click();
      await go(t.nav.users);
      await shot("users");
      await go(t.nav.audit);
      await button(t.audit.verify).click();
      await shot("audit");
      await go(t.nav.export);
      await button(t.export.submit).click();
      await expect(page.getByText(t.export.sample)).toBeVisible();
      await shot("export");
    } finally {
      await close();
    }
    void app;
    // The setup page needs its own start.
    const empty = mkdtempSync(path.join(tmpdir(), "tn-no-database-"));
    const second = await start({ TN_MOCK_EXIT: "3", LOCALAPPDATA: empty });
    try {
      await second.page.setViewportSize({ width: run.width, height: run.height });
      if (run.language === "ta") await second.page.getByRole("button", { name: "தமிழ்" }).click();
      await expect(second.page.getByRole("heading", { name: t.engine.setupTitle })).toBeVisible();
      await second.page.screenshot({ path: path.join(out, `${run.name}-90-setup.png`) });
    } finally {
      await second.close();
    }
    expect(problems).toEqual([]);
  });
}
