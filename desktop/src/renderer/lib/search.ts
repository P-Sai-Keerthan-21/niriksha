/**
 * The search form, its filter, and the filter in words.
 *
 * Every search is described from the form, so the sentence above a result and the fields
 * behind "Correct this search" can never say different things.
 */

import type {
  CallFilter, Direction, Kind, Tool, Understood,
} from "../../shared/types";
import type { Dict } from "../i18n/en";
import { addDays, formatDay, shortTime, splitMoment } from "./format";

export interface SearchForm {
  number: string;
  contact: string;
  fromDay: string;
  fromTime: string;
  /** Included, unless a time is given. */
  toDay: string;
  toTime: string;
  direction: Direction | "";
  kind: Kind | "";
  dailyFrom: string;
  dailyTo: string;
  evidenceId: string;
}

export const EMPTY_FORM: SearchForm = {
  number: "", contact: "", fromDay: "", fromTime: "", toDay: "", toTime: "",
  direction: "", kind: "", dailyFrom: "", dailyTo: "", evidenceId: "",
};

export type FormError =
  | "required" | "phone" | "day" | "needsDay" | "order" | "bothTimes" | "sameTimes" | "time" | "needsNumber";
export type FormErrors = Partial<Record<keyof SearchForm, FormError>>;

/** Tamil and other Unicode digits become 0-9, as in the backend. */
export function plainDigits(text: string): string {
  return text.normalize("NFKC").replace(/\p{Nd}/gu, (digit) => {
    const code = digit.codePointAt(0) ?? 0;
    let zero = code;
    while (/^\p{Nd}$/u.test(String.fromCodePoint(zero - 1)) && code - zero < 9) zero -= 1;
    return String(code - zero);
  });
}

export function looksLikePhone(text: string): boolean {
  const plain = plainDigits(text).trim();
  const digits = plain.replace(/\D/g, "");
  return /^\+?[\d\s().-]+$/.test(plain) && digits.length >= 3 && digits.length <= 15;
}

/** "2200", "9" and "9.30" become "22:00", "09:00" and "09:30". Null for anything else. */
export function readTime(text: string): string | null {
  const found = /^(\d{1,2})(?:[:.]?(\d\d)(:\d\d)?)?$/.exec(plainDigits(text).trim());
  if (!found) return null;
  const [, hour = "", minute = "00", seconds = ""] = found;
  return Number(hour) < 24 && Number(minute) < 60 ? `${hour.padStart(2, "0")}:${minute}${seconds}` : null;
}

const moment = (day: string, time: string): string => `${day}T${time || "00:00"}:00+05:30`
  .replace(/(T\d\d:\d\d:\d\d):00\+/, "$1+");

export function checkForm(tool: Tool, form: SearchForm): FormErrors {
  const errors: FormErrors = {};
  const needsNumber = tool === "NUMBER_SUMMARY" || tool === "CONTACTS";
  if (!form.number.trim()) {
    if (needsNumber) errors.number = "required";
    if (form.contact.trim()) errors.contact = "needsNumber";
    if (form.direction) errors.direction = "needsNumber";
  } else if (!looksLikePhone(form.number)) errors.number = "phone";
  if (form.contact.trim() && !errors.contact && !looksLikePhone(form.contact)) errors.contact = "phone";
  for (const [day, time] of [["fromDay", "fromTime"], ["toDay", "toTime"]] as const) {
    if (form[time] && !form[day]) errors[day] = "needsDay";
    const year = Number(form[day].slice(0, 4));
    if (form[day] && (year < 1990 || year > 2100)) errors[day] = "day";
  }
  for (const time of ["fromTime", "toTime", "dailyFrom", "dailyTo"] as const) {
    if (form[time] && readTime(form[time]) === null) errors[time] = "time";
  }
  if (!errors.fromDay && !errors.toDay && !errors.fromTime && !errors.toTime && form.fromDay && form.toDay) {
    const { start, end } = periodOf(form);
    if (start && end && Date.parse(end) <= Date.parse(start)) errors.toDay = "order";
  }
  if (errors.dailyFrom || errors.dailyTo) return errors;
  if (Boolean(form.dailyFrom) !== Boolean(form.dailyTo)) errors.dailyTo = "bothTimes";
  else if (form.dailyFrom && form.dailyFrom === form.dailyTo) errors.dailyTo = "sameTimes";
  return errors;
}

/** ``end`` is not included in the search, so a last day without a time ends at midnight after it. */
export function periodOf(form: SearchForm): { start?: string; end?: string } {
  const period: { start?: string; end?: string } = {};
  if (form.fromDay) period.start = moment(form.fromDay, form.fromTime);
  if (form.toDay) {
    period.end = form.toTime
      ? moment(form.toDay, form.toTime)
      : moment(addDays(form.toDay, 1), "");
  }
  return period;
}

/** Only for a form without errors. */
export function toFilter(tool: Tool, form: SearchForm): CallFilter {
  const filter: CallFilter = periodOf(form);
  if (tool === "SHARED_NUMBERS") return filter;
  if (form.number.trim()) filter.number = form.number.trim();
  if (form.contact.trim() && tool !== "CONTACTS") filter.contact = form.contact.trim();
  if (form.direction) filter.direction = form.direction;
  if (form.kind) filter.kind = form.kind;
  if (form.dailyFrom) filter.daily_from = form.dailyFrom;
  if (form.dailyTo) filter.daily_to = form.dailyTo;
  if (form.evidenceId) filter.evidence_id = form.evidenceId;
  return filter;
}

export function fromFilter(filter: CallFilter): SearchForm {
  const start = filter.start ? splitMoment(filter.start) : null;
  const end = filter.end ? splitMoment(filter.end) : null;
  const midnight = end?.time === "00:00:00";
  return {
    number: filter.number ?? "",
    contact: filter.contact ?? "",
    fromDay: start?.day ?? "",
    fromTime: start && start.time !== "00:00:00" ? shortTime(start.time) : "",
    toDay: end ? (midnight ? addDays(end.day, -1) : end.day) : "",
    toTime: end && !midnight ? shortTime(end.time) : "",
    direction: filter.direction ?? "",
    kind: filter.kind ?? "",
    dailyFrom: filter.daily_from ? shortTime(filter.daily_from) : "",
    dailyTo: filter.daily_to ? shortTime(filter.daily_to) : "",
    evidenceId: filter.evidence_id ?? "",
  };
}

/**
 * The search behind an answer. The filter that ran is preferred: ``understood`` writes one
 * night and the same hours on two days in the same way.
 */
export function fromUnderstood(understood: Understood, ran?: CallFilter | null): SearchForm {
  if (ran) return fromFilter(ran);
  return {
    ...EMPTY_FORM,
    number: understood.number ?? "",
    contact: understood.contact ?? "",
    fromDay: understood.first_day ?? "",
    toDay: understood.last_day ?? "",
    direction: understood.direction ?? "",
    kind: understood.kind ?? "",
    dailyFrom: understood.daily_from ? shortTime(understood.daily_from) : "",
    dailyTo: understood.daily_to ? shortTime(understood.daily_to) : "",
  };
}

export interface SearchWords {
  tool: Tool;
  number: string;
  contact: string;
  direction: Direction | "";
  kind: Kind | "";
  from: string;
  to: string;
  /** Set if the period is exactly one whole day. */
  day: string;
  dailyFrom: string;
  dailyTo: string;
  file: string;
}

export function describeSearch(t: Dict, tool: Tool, form: SearchForm, fileName = ""): string {
  const point = (day: string, time: string): string =>
    day ? `${formatDay(day, t)}${time ? `, ${time}` : ""}` : "";
  const oneDay = form.fromDay !== "" && form.fromDay === form.toDay && !form.fromTime && !form.toTime;
  return t.describeSearch({
    tool,
    number: form.number.trim(),
    contact: form.contact.trim(),
    direction: form.direction,
    kind: form.kind,
    from: point(form.fromDay, form.fromTime),
    to: point(form.toDay, form.toTime),
    day: oneDay ? formatDay(form.fromDay, t) : "",
    dailyFrom: form.dailyFrom,
    dailyTo: form.dailyTo,
    file: fileName,
  });
}

/**
 * What a statement covers beyond the search itself: one contact, or one day.
 * `t` is the language of the answer. A contact that is itself the `value` is not named twice.
 */
export function narrowed(t: Dict, part: CallFilter | null | undefined, whole: SearchForm, value = ""): string[] {
  if (!part) return [];
  const own = fromFilter(part);
  const extra: string[] = [];
  if (own.contact && own.contact !== whole.contact && own.contact !== value) extra.push(t.ask.withContact(own.contact));
  if (own.number && own.number !== whole.number) extra.push(t.ask.forNumber(own.number));
  if (own.fromDay && (own.fromDay !== whole.fromDay || own.toDay !== whole.toDay)) {
    extra.push(own.fromDay === own.toDay
      ? t.ask.onDay(formatDay(own.fromDay, t))
      : t.ask.fromTo(formatDay(own.fromDay, t), own.toDay ? formatDay(own.toDay, t) : ""));
  }
  return extra;
}
