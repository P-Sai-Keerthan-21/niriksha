import { describe, expect, it } from "vitest";

import type { Understood } from "../../src/shared/types";
import { readStatement } from "../../src/renderer/lib/statement";
import { en } from "../../src/renderer/i18n/en";
import { ta } from "../../src/renderer/i18n/ta";
import { ApiError } from "../../src/renderer/lib/api";
import { bucketsOf } from "../../src/renderer/lib/buckets";
import { describeCode, describeError } from "../../src/renderer/lib/errors";
import {
  addDays, formatBytes, formatDay, formatDuration, formatMoment, formatMoney, phoneParts, readableDates,
} from "../../src/renderer/lib/format";
import { parseRupees } from "../../src/renderer/lib/money";
import { checkRules, PROPOSED_RULES, readRules } from "../../src/renderer/lib/rules";
import { assistantLight, engineAndDatabase } from "../../src/renderer/lib/services";
import { pageOfView } from "../../src/renderer/lib/views";
import { isSynthetic } from "../../src/renderer/lib/synthetic";
import {
  checkForm, describeSearch, EMPTY_FORM, fromFilter, fromUnderstood, looksLikePhone, narrowed, periodOf, plainDigits, readTime, toFilter,
} from "../../src/renderer/lib/search";

/** Names of the product, written the same way in both languages. */
const BRAND = ["app.name", "app.tagline", "status.program", "status.assistant", "dashboard.assistant"];

type Tree = Record<string, unknown>;
function leaves(tree: Tree, at = ""): [string, unknown][] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === "object" && value !== null ? leaves(value as Tree, `${at}${key}.`) : [[at + key, value] as [string, unknown]]);
}

describe("the two dictionaries", () => {
  // Codes live in open maps, so the type alone does not find a missing one.
  it("have the same keys", () => {
    expect(leaves(ta).map(([key]) => key)).toEqual(leaves(en).map(([key]) => key));
  });
  it("have no empty text, and Tamil letters in nearly every Tamil text", () => {
    for (const [key, text] of [...leaves(en), ...leaves(ta)]) if (typeof text === "string") expect(text.trim(), key).not.toBe("");
    const latin = leaves(ta).filter(([, text]) => typeof text === "string" && !/[\u0b80-\u0bff]/.test(text)).map(([key]) => key);
    expect(latin.filter((key) => !BRAND.includes(key))).toEqual(["evidence.types.CSV", "evidence.types.EXCEL", "evidence.types.PDF_TEXT", "fields.imei", "fields.imsi", "search.timeFormat", "source.sha", "timeline.to"]);
  });
  it("never call anything proven", () => {
    for (const [key, text] of leaves(en)) if (typeof text === "string") expect(text, key).not.toMatch(/\bproven\b|\bproves\b/i);
  });
  it("keep placeholders for templates in both languages", () => {
    expect(ta.errors.placeholder_malformed).toContain("{{reply_by}}");
  });
});

describe("the search in words", () => {
  const number = "+919000000101";
  const words = (form: Partial<typeof EMPTY_FORM>, tool: Parameters<typeof describeSearch>[1] = "CALLS") =>
    [en, ta].map((t) => describeSearch(t, tool, { ...EMPTY_FORM, ...form }));

  it("names number, side and period", () => {
    const [english, tamil] = words({ number, direction: "INCOMING", fromDay: "2026-03-01", toDay: "2026-03-31" });
    expect(english).toBe("Calls received by +919000000101 from 1 Mar 2026 to 31 Mar 2026");
    expect(tamil).toBe("+919000000101 எண்ணுக்கு வந்த அழைப்புகள், 1 மார் 2026 முதல் 31 மார் 2026 வரை");
  });
  it("says one day, and tells one night from the same hours each day", () => {
    expect(words({ number, fromDay: "2026-03-04", toDay: "2026-03-04" }, "CONTACTS")[0])
      .toBe("Numbers in contact, counted from calls made or received by +919000000101 on 4 Mar 2026");
    expect(words({ dailyFrom: "22:00", dailyTo: "05:00" })[0]).toBe("Calls of all numbers, each day from 22:00 to 05:00");
  });
  it("carries every condition in both languages", () => {
    const form = { number, contact: "+919000000102", kind: "SMS" as const, direction: "OUTGOING" as const, fromDay: "2026-03-01", dailyFrom: "22:00", dailyTo: "05:00" };
    for (const text of words(form)) for (const part of [number, "+919000000102", "2026", "22:00", "05:00"]) expect(text).toContain(part);
  });
});

describe("the search form", () => {
  it("finds what is missing or wrong", () => {
    expect(checkForm("CONTACTS", EMPTY_FORM)).toEqual({ number: "required" });
    expect(checkForm("CALLS", { ...EMPTY_FORM, contact: "9000000102" })).toEqual({ contact: "needsNumber" });
    expect(checkForm("CALLS", { ...EMPTY_FORM, number: "abc" })).toEqual({ number: "phone" });
    expect(checkForm("CALLS", { ...EMPTY_FORM, fromDay: "2026-03-05", toDay: "2026-03-04" })).toEqual({ toDay: "order" });
    expect(checkForm("CALLS", { ...EMPTY_FORM, toTime: "10:00" })).toEqual({ toDay: "needsDay" });
    expect(checkForm("CALLS", { ...EMPTY_FORM, dailyFrom: "10:00" })).toEqual({ dailyTo: "bothTimes" });
    expect(checkForm("CALLS", { ...EMPTY_FORM, fromDay: "2026-03-04", toDay: "2026-03-04" })).toEqual({});
  });
  it("includes the last day, and survives the way to the filter and back", () => {
    const form = { ...EMPTY_FORM, number: "+919000000101", fromDay: "2026-02-28", toDay: "2026-02-28", dailyFrom: "22:00", dailyTo: "05:00" };
    expect(periodOf(form)).toEqual({ start: "2026-02-28T00:00:00+05:30", end: "2026-03-01T00:00:00+05:30" });
    expect(fromFilter(toFilter("CALLS", form))).toEqual(form);
  });
  it("prefers the search that ran over the one that was understood", () => {
    const understood = { tool: "CALLS", number: "+919000000101", first_day: "2026-03-04", last_day: "2026-03-04" } as Understood;
    expect(fromUnderstood(understood).fromDay).toBe("2026-03-04");
    expect(fromUnderstood(understood, { number: "+919000000102" }).number).toBe("+919000000102");
  });
  it("reads a time in the ways people type it, and never guesses", () => {
    for (const [typed, read] of [["2200", "22:00"], ["9", "09:00"], ["9.30", "09:30"], ["௨௨:௦௦", "22:00"], ["10:00:30", "10:00:30"]]) expect(readTime(typed ?? "")).toBe(read);
    for (const typed of ["24:00", "10 pm", "9:5", "10:60"]) expect(readTime(typed)).toBeNull();
    expect(checkForm("CALLS", { ...EMPTY_FORM, fromDay: "2026-03-04", fromTime: "25:00" })).toEqual({ fromTime: "time" });
  });
  it("reads Tamil digits", () => {
    expect(plainDigits("௯௦௦௦0")).toBe("90000");
    expect(looksLikePhone("௯௦௦௦௦ ௦௦௧௦௧")).toBe(true);
    expect(looksLikePhone("12")).toBe(false);
  });
});

describe("the limits of the leads", () => {
  it("accepts the proposed ones and names the wrong ones", () => {
    expect(checkRules(PROPOSED_RULES).size).toBe(0);
    expect(readRules(PROPOSED_RULES)).toMatchObject({ spike_factor: 3, min_round_rupees: 10_000, night_from: "23:00" });
    const wrong = checkRules({ ...PROPOSED_RULES, rapid_percent: "101", min_night_calls: "2.5", night_to: "" });
    expect([...wrong].sort()).toEqual(["min_night_calls", "night_to", "rapid_percent"]);
    expect(readRules({ ...PROPOSED_RULES, min_round_rupees: "1,00,000" }).min_round_rupees).toBe(100_000);
  });
});

describe("dates, money and sizes", () => {
  it("shows Indian time whatever the time zone of the text", () => {
    expect(formatMoment("2026-03-03T16:15:00Z", en)).toBe("3 Mar 2026, 21:45");
    expect(formatMoment("2026-03-03T23:59:59+05:30", en, true)).toBe("3 Mar 2026, 23:59:59");
    expect(formatMoment("nonsense", en)).toBe("nonsense");
    expect(formatDay("2026-13-01", en)).toBe("2026-13-01");
    expect(addDays("2028-02-28", 1)).toBe("2028-02-29");
    expect(readableDates("at 2026-03-03 10:00:00 IST.", en)).toBe("at 3 Mar 2026, 10:00.");
    expect(readableDates("2026-03-04: from 2026-03-01 to 2026-03-10.", en)).toBe("4 Mar 2026: from 1 Mar 2026 to 10 Mar 2026.");
    for (const kept of ["REF-2026-03-04", "2026-03-04.csv", "2026-03-041", "2026-13-01"]) expect(readableDates(kept, en)).toBe(kept);
  });
  it("groups money the Indian way without rounding", () => {
    expect(formatMoney(12_345_650)).toBe("₹1,23,456.50");
    expect(formatMoney(-5)).toBe("-₹0.05");
    expect(parseRupees("5000.5")).toBe(500_050);
    expect(parseRupees("")).toBeNull();
    expect(parseRupees("12.345")).toBeUndefined();
  });
  it("splits numbers for reading only", () => {
    expect(phoneParts("+919000000101").join("")).toBe("+919000000101");
    expect(formatDuration(3909, en)).toBe("1 h 05 min 09 s");
    expect(formatBytes(48_213)).toBe("47 KB");
  });
});

describe("errors in plain words", () => {
  const conflict = (detail: string) => describeError(new ApiError(409, "conflict", detail), en);
  it("uses the reason of a conflict, not only its code", () => {
    expect(conflict("this folder holds the program's own files; choose the evidence folder")).toBe(en.conflicts.ownFolder);
    expect(conflict("the document could not be saved; is the disk full?")).toBe(en.conflicts.notSaved);
    expect(conflict("something new")).toBe(en.errors.conflict);
    expect(describeError(new ApiError(409, "conflict", "this template is already stored"), ta)).toBe(ta.conflicts.templateStored);
  });
  it("never shows the technical text of an unknown code", () => {
    expect(describeError(new ApiError(500, null, "psycopg.errors"), en)).not.toContain("psycopg");
    expect(describeCode(en.limitations, "SOMETHING_NEW", en)).toBe(en.unknownCode("SOMETHING_NEW"));
    expect(describeCode(en.limitations, "constructor", en)).toBe(en.unknownCode("constructor"));
  });
});

describe("a statement that is not confirmed", () => {
  const claim = {
    kind: "CALCULATED_SUMMARY", status: "PARTIALLY_SUPPORTED", text: "internal filler", statement: null,
    explanation: [], citations: [], measure: "incoming calls", measure_ta: "உள்வரும் அழைப்புகள்", calculated_value: 24,
  } as const;
  it("names what is in doubt, and never the filler text", () => {
    expect(readStatement({ ...claim, explanation: [], citations: [] }, "en", en)).toEqual(
      { label: "incoming calls", value: "24", full: en.ask.unconfirmed });
    expect(readStatement({ ...claim, explanation: [], citations: [] }, "ta", ta).label).toBe("உள்வரும் அழைப்புகள்");
    const wrong = readStatement({ ...claim, status: "UNSUPPORTED", explanation: [], citations: [] }, "en", en);
    expect(JSON.stringify(wrong)).not.toMatch(/24|filler/);
    expect(readStatement({ ...claim, measure: null, explanation: [], citations: [] }, "en", en).value).toBe(en.ask.unconfirmed);
  });
});

describe("the screen behind an answer", () => {
  const records = {
    topic: "PAYMENTS", number: null, account: "000111222333", side: "DEBIT", min_paise: 1_500_001, first_day: "2026-03-01", last_day: null,
  };
  const open = (values: object): unknown => pageOfView("PAYMENTS", { records: { ...records, ...values } } as never);
  it("starts with the same search of the payments", () => {
    expect(open({})).toEqual({ page: "search", tab: "PAYMENTS", payments: {
      account: "000111222333", side: "DEBIT", least: "15000.01", fromDay: "2026-03-01", fromTime: "", toDay: "", toTime: "",
    } });
    expect(open({ number: "+919000000101" })).toEqual({ page: "numbers", number: "+919000000101" });
    expect(open({ topic: "SUMMARY" })).toEqual({ page: "search", tab: "PAYMENTS" });
  });
});

describe("the bars of the timeline", () => {
  const day = (text: string, count = 1, kind: "CALL" | "SMS" = "CALL") => ({ day: text, kind, count });
  it("keep the place of days without a record", () => {
    const { unit, buckets } = bucketsOf([day("2026-03-05", 2, "SMS"), day("2026-03-01"), day("2026-03-05", 4)]);
    expect([unit, buckets.length, buckets.map((one) => one.total)]).toEqual(["day", 5, [1, 0, 0, 0, 6]]);
    expect(buckets[4]?.counts).toEqual({ SMS: 2, CALL: 4 });
  });
  it("put long periods into weeks and months without losing a record", () => {
    for (const [last, unit] of [["2026-06-30", "week"], ["2028-02-29", "month"]] as const) {
      const found = bucketsOf([day("2026-01-31", 3), day("2026-04-02", 5), day(last, 7)]);
      expect(found.unit).toBe(unit);
      expect(found.buckets.reduce((sum, one) => sum + one.total, 0)).toBe(15);
      expect(found.buckets.at(-1)?.to).toBe(last);
      found.buckets.slice(1).forEach((one, index) => expect(one.from).toBe(addDays(found.buckets[index]?.to ?? "", 1)));
    }
    expect(bucketsOf([]).buckets).toEqual([]);
  });
});

describe("the state of the system", () => {
  it("tells an engine that is gone from a database that is gone", () => {
    expect(engineAndDatabase({})).toEqual(["checking", "checking"]);
    expect(engineAndDatabase({ data: {} })).toEqual(["ok", "ok"]);
    expect(engineAndDatabase({ error: new ApiError(503, null, "database unavailable") })).toEqual(["ok", "error"]);
    expect(engineAndDatabase({ error: new ApiError(0, "engine_unavailable", "") })).toEqual(["error", "checking"]);
  });
  it("never calls a missing model ready", () => {
    expect([undefined, "READY", "NOT_LOADED", "LOADING", "MODEL_MISSING", "SOMETHING_NEW"].map(assistantLight))
      .toEqual(["checking", "ok", "ok", "starting", "off", "off"]);
  });
  it("marks invented cases only", () => {
    expect(["SYN-101/2026", "SYN 014/2026", "SYNOD 1/2026", "101/2026"].map(isSynthetic)).toEqual([true, true, false, false]);
  });
});

describe("what a statement covers", () => {
  const contact = { number: "+919000000201", contact: "+919000000202" };
  const whole = { ...EMPTY_FORM, number: "+919000000201" };
  it("is written in the language of the answer", () => {
    expect(narrowed(ta, contact, whole, "23")).toEqual(["+919000000202 உடன்"]);
    expect(narrowed(en, contact, whole, "23")).toEqual(["with +919000000202"]);
  });
  it("does not name the contact twice", () => {
    expect(narrowed(en, contact, whole, "+919000000202")).toEqual([]);
  });
});
