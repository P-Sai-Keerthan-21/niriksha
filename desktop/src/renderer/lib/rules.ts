/** The limits behind the leads: texts of the form, their allowed ranges, and the request. */

import type { LeadType, Rules } from "../../shared/types";
import { plainDigits, readTime } from "./search";

export type RuleTexts = Record<keyof Rules, string>;
type NumberRule = Exclude<keyof Rules, "night_from" | "night_to">;

export const LEAD_TYPES: LeadType[] = [
  "NIGHT_ACTIVITY", "ACTIVITY_SPIKE", "CALL_FORWARDING", "RAPID_CREDIT_DEBIT", "ROUND_AMOUNTS",
  "CALL_NEAR_PAYMENT", "SHARED_IP"];

/** Name, lowest and highest value, as in the backend. */
export const NUMBER_RULES: readonly (readonly [NumberRule, number, number])[] = [
  ["min_night_calls", 1, 10_000], ["spike_factor", 1.1, 100], ["min_spike_calls", 2, 100_000],
  ["forward_seconds", 1, 120], ["min_forwarded", 1, 10_000], ["rapid_minutes", 1, 10_080],
  ["rapid_percent", 1, 100], ["min_rapid_rupees", 1, 1_000_000_000], ["round_rupees", 1, 1_000_000_000],
  ["min_round_rupees", 1, 1_000_000_000], ["near_minutes", 1, 1440],
];

export const PROPOSED_RULES: RuleTexts = {
  night_from: "23:00", night_to: "05:00", min_night_calls: "3", spike_factor: "3", min_spike_calls: "10",
  forward_seconds: "10", min_forwarded: "2", rapid_minutes: "60", rapid_percent: "80",
  min_rapid_rupees: "1000", round_rupees: "1000", min_round_rupees: "10000", near_minutes: "15",
};

function read(name: NumberRule, text: string): number {
  const plain = plainDigits(text).replace(/[\s,]/g, "");
  return (name === "spike_factor" ? /^\d+(\.\d+)?$/ : /^\d+$/).test(plain) ? Number(plain) : Number.NaN;
}

export function checkRules(texts: RuleTexts): ReadonlySet<keyof Rules> {
  const wrong = new Set<keyof Rules>();
  for (const name of ["night_from", "night_to"] as const) if (readTime(texts[name]) === null) wrong.add(name);
  for (const [name, min, max] of NUMBER_RULES) {
    const value = read(name, texts[name]);
    if (!(value >= min && value <= max)) wrong.add(name);
  }
  return wrong;
}

/** Only for texts without errors. */
export function readRules(texts: RuleTexts): Rules {
  const numbers = Object.fromEntries(NUMBER_RULES.map(([name]) => [name, read(name, texts[name])]));
  return { ...numbers, night_from: texts.night_from, night_to: texts.night_to } as unknown as Rules;
}
