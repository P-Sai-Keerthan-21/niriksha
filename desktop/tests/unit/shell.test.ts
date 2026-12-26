import { describe, expect, it } from "vitest";

import { outcomeOf, type ImportJob } from "../../src/renderer/lib/imports";
import { shortcutOf } from "../../src/renderer/lib/shortcuts";

const press = (code: string, ...held: ("altKey" | "ctrlKey" | "shiftKey" | "metaKey")[]) =>
  shortcutOf({ code, altKey: false, ctrlKey: false, shiftKey: false, metaKey: false, ...Object.fromEntries(held.map((key) => [key, true])) });

describe("the shortcuts", () => {
  it("open the pages of the case and the general screens, and lock", () => {
    expect(press("Digit2", "altKey")).toEqual({ to: "case", at: 1 });
    expect(press("Digit1", "ctrlKey")).toEqual({ to: "general", at: 0 });
    expect(press("KeyL", "ctrlKey")).toEqual({ to: "lock" });
  });
  it("leave typing alone, also with AltGr", () => {
    expect([press("Digit2"), press("Digit2", "shiftKey"), press("Digit2", "altKey", "ctrlKey"), press("KeyL"), press("KeyC", "ctrlKey"), press("Digit0", "altKey")])
      .toEqual([null, null, null, null, null, null]);
  });
});

describe("the message about finished imports", () => {
  const job = (evidenceId: string, state: ImportJob["state"], status?: string): ImportJob => ({
    caseId: "c", evidenceId, name: evidenceId, state, replace: false, startedAt: 0, ...(status && { summary: { status } as ImportJob["summary"] & object }),
  });
  it("counts the files of this round only, and never a failure as done", () => {
    const jobs = [job("old", "done", "SUCCEEDED"), job("a", "done", "SUCCEEDED"), job("b", "done", "FAILED"), job("c", "failed"), job("d", "replace")];
    expect(outcomeOf(jobs, new Set(["a", "b", "c", "d"]))).toEqual({ done: 1, open: 3 });
  });
});
