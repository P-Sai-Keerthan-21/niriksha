/**
 * Splits a checked statement of the backend into what is new in it and what only repeats
 * the search, which already stands above the answer. A wording that is not recognised is
 * shown whole. The full statement always stays available under the details.
 */

import type { CheckedClaim } from "../../shared/types";
import type { Dict } from "../i18n/en";
import { formatMoment, readableDates } from "./format";

const COUNTED = [
  /^In the imported records, (.+?): (.+?)\. Searched: .+\.$/s,
  /^இறக்குமதி செய்யப்பட்ட பதிவுகளில், (.+?): (.+?)\. தேடப்பட்டது: .+\.$/s,
];
const RECORDED = [/^Recorded in .+?: (calling number .+)\.$/s, /^பதிவு \(.+?\): (.+)\.$/s];

export interface Statement {
  label: string | null;
  value: string;
  full: string;
}

export function readStatement(claim: CheckedClaim, language: "en" | "ta", t: Dict): Statement {
  const written = (language === "ta" ? claim.statement_ta : claim.statement) ?? claim.statement;
  if (!written) {
    // Not confirmed, so the backend writes no sentence. Name what is in doubt.
    const measure = (language === "ta" ? claim.measure_ta : claim.measure) ?? claim.measure;
    const value = claim.calculated_value;
    if (!measure) return { label: null, value: t.ask.unconfirmed, full: t.ask.unconfirmed };
    if (claim.status !== "PARTIALLY_SUPPORTED" || value === null || value === undefined) {
      return { label: null, value: `${measure.charAt(0).toUpperCase()}${measure.slice(1)}`, full: t.ask.unconfirmed };
    }
    const shown = typeof value === "string" && /^\d{4}-\d\d-\d\dT/.test(value) ? formatMoment(value, t) : readableDates(String(value), t);
    return { label: measure, value: shown, full: t.ask.unconfirmed };
  }
  const full = readableDates(written, t);
  for (const pattern of COUNTED) {
    const found = pattern.exec(written);
    if (found) {
      return { label: found[1] ?? null, value: readableDates(found[2] ?? "", t), full };
    }
  }
  for (const pattern of RECORDED) {
    const found = pattern.exec(written);
    if (found) return { label: null, value: readableDates(found[1] ?? "", t), full };
  }
  return { label: null, value: full, full };
}
