/** Dates, amounts and sizes. Every time is shown as Indian time, which the screen states once. */

import type { Dict } from "../i18n/en";

const IST_MINUTES = 330;
const two = (value: number): string => String(value).padStart(2, "0");

function inIndia(moment: string): Date | null {
  const time = Date.parse(moment);
  return Number.isNaN(time) ? null : new Date(time + IST_MINUTES * 60_000);
}

/** "3 Mar 2026, 21:45". Unreadable input is returned as it is. */
export function formatMoment(moment: string, t: Dict, seconds = false): string {
  const at = inIndia(moment);
  if (!at) return moment;
  const clock = `${two(at.getUTCHours())}:${two(at.getUTCMinutes())}`;
  return `${dayText(at, t)}, ${clock}${seconds ? `:${two(at.getUTCSeconds())}` : ""}`;
}

/** "3 Mar 2026", from a calendar date without a time. */
export function formatDay(day: string, t: Dict): string {
  const at = /^\d{4}-\d\d-\d\d$/.test(day) ? new Date(`${day}T00:00:00Z`) : null;
  return at && !Number.isNaN(at.getTime()) ? dayText(at, t) : day;
}

function dayText(at: Date, t: Dict): string {
  return `${at.getUTCDate()} ${t.months[at.getUTCMonth()]} ${at.getUTCFullYear()}`;
}

/** The Indian calendar date of a moment, as YYYY-MM-DD, and its time as HH:MM:SS. */
export function splitMoment(moment: string): { day: string; time: string } | null {
  const at = inIndia(moment);
  if (!at) return null;
  const [day = "", time = ""] = at.toISOString().split("T");
  return { day, time: time.slice(0, 8) };
}

export function addDays(day: string, count: number): string {
  const at = new Date(`${day}T00:00:00Z`);
  at.setUTCDate(at.getUTCDate() + count);
  return at.toISOString().slice(0, 10);
}

/** "22:00:00" becomes "22:00"; seconds stay if there are any. */
export const shortTime = (time: string): string =>
  /^\d\d:\d\d:00/.test(time) ? time.slice(0, 5) : time.slice(0, 8);

const counts = new Intl.NumberFormat("en-IN");
export const formatCount = (value: number): string => counts.format(value);

/** Whole paise to "₹1,23,456.50". Computed with integers, so nothing is rounded. */
export function formatMoney(paise: number): string {
  const size = Math.abs(paise);
  const rupees = counts.format(Math.floor(size / 100));
  return `${paise < 0 ? "-" : ""}₹${rupees}.${two(size % 100)}`;
}

/** "2 h 05 min 09 s" */
export function formatDuration(seconds: number, t: Dict): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  const { hour, minute, second } = t.units;
  if (hours > 0) return `${formatCount(hours)} ${hour} ${two(minutes)} ${minute} ${two(rest)} ${second}`;
  if (minutes > 0) return `${minutes} ${minute} ${two(rest)} ${second}`;
  return `${rest} ${second}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  let value = bytes;
  let unit = "B";
  for (const next of ["KB", "MB", "GB", "TB"]) {
    if (value < 1024) break;
    value /= 1024;
    unit = next;
  }
  return `${value < 10 ? value.toFixed(1) : Math.round(value)} ${unit}`;
}

/** Parts of a number for display. Joined without a space they are the exact number again. */
export function phoneParts(value: string): string[] {
  const indian = /^(\+91)(\d{5})(\d{5})$/.exec(value);
  return indian ? indian.slice(1) : [value];
}

/** Replaces the backend's "2026-03-03 10:00:00 IST" by the way dates look on this screen. */
export function readableDates(text: string, t: Dict): string {
  return text.replace(/\b(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d) IST\b/g,
    (_all, day: string, time: string) => `${formatDay(day, t)}, ${shortTime(time)}`)
    // A day alone, but never a part of a longer number or name.
    .replace(/(?<![\w/.-])\d{4}-\d\d-\d\d(?![\w/-]|\.\w)/g, (day) => formatDay(day, t));
}
