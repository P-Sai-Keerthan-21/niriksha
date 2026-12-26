/** Counts per day, put into as many bars as can be read: days, weeks or months. */

import { addDays } from "./format";
import type { DayEvents, EventKind } from "../../shared/types";

export type Unit = "day" | "week" | "month";
export interface Bucket {
  from: string;
  /** The last day that belongs to it. */
  to: string;
  counts: Partial<Record<EventKind, number>>;
  total: number;
}

const MOST_BARS = 62;
const daysBetween = (first: string, last: string): number =>
  Math.round((Date.parse(`${last}T00:00:00Z`) - Date.parse(`${first}T00:00:00Z`)) / 86_400_000) + 1;

function endOfMonth(day: string): string {
  const at = new Date(`${day.slice(0, 7)}-01T00:00:00Z`);
  at.setUTCMonth(at.getUTCMonth() + 1);
  return addDays(at.toISOString().slice(0, 10), -1);
}

/** Days without a record keep their place, or a gap would look like continuous activity. */
export function bucketsOf(days: readonly DayEvents[]): { unit: Unit; buckets: Bucket[] } {
  const sorted = days.map((one) => one.day).sort();
  const [first] = sorted;
  const last = sorted.at(-1);
  if (!first || !last) return { unit: "day", buckets: [] };
  const span = daysBetween(first, last);
  const unit: Unit = span <= MOST_BARS ? "day" : span <= MOST_BARS * 7 ? "week" : "month";
  const buckets: Bucket[] = [];
  for (let from = first; from <= last;) {
    const to = unit === "day" ? from : unit === "week" ? addDays(from, 6) : endOfMonth(from);
    buckets.push({ from, to: to > last ? last : to, counts: {}, total: 0 });
    from = addDays(to, 1);
  }
  let at = 0;
  for (const one of [...days].sort((a, b) => a.day.localeCompare(b.day))) {
    while (buckets[at] && one.day > (buckets[at]?.to ?? "")) at += 1;
    const bucket = buckets[at];
    if (!bucket) break;
    bucket.counts[one.kind] = (bucket.counts[one.kind] ?? 0) + one.count;
    bucket.total += one.count;
  }
  return { unit, buckets };
}
