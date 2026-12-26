/** Shows the stored fields of a record in the words and formats of the screen. */

import type { Dict } from "../i18n/en";
import { describeCode, lookup } from "./errors";
import { formatBytes, formatDay, formatDuration, formatMoment, formatMoney } from "./format";

/** The value for reading, or null if the file did not state one. */
export function fieldText(name: string, value: unknown, t: Dict, hasTime = true): string | null {
  if (value === null || value === undefined || value === "") return null;
  if (typeof value === "boolean") return value ? t.yes : t.no;
  if (typeof value === "number") {
    if (name.endsWith("_paise")) return formatMoney(value);
    if (name.endsWith("_seconds")) return formatDuration(value, t);
    if (name.endsWith("_bytes")) return formatBytes(value);
    return String(value);
  }
  if (typeof value !== "string") return JSON.stringify(value);
  if (name === "call_type") return describeCode(t.callTypes, value, t, value);
  if (/^\d{4}-\d\d-\d\dT/.test(value)) {
    return name === "transaction_at" && !hasTime
      ? `${formatMoment(value, t).split(",")[0] ?? ""} (${t.common.noTime})`
      : formatMoment(value, t, true);
  }
  return /^\d{4}-\d\d-\d\d$/.test(value) ? formatDay(value, t) : value;
}

export function fieldName(name: string, t: Dict): string {
  return lookup(t.fields, name) ?? name;
}

export function readableFields(fields: Record<string, unknown>, t: Dict): [string, string][] {
  const hasTime = fields.has_time !== false;
  return Object.entries(fields).flatMap(([name, value]) => {
    const text = fieldText(name, value, t, hasTime);
    return text === null ? [] : [[fieldName(name, t), text] as [string, string]];
  });
}

/** The day, and the time only if the file states one. */
export function paymentMoment(at: string, hasTime: boolean, t: Dict): string {
  return fieldText("transaction_at", at, t, hasTime) ?? "";
}
