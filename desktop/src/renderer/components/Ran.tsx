/** Which search the results below belong to. The form above may already say something else. */

import { useApp } from "../app/context";
import type { Dict } from "../i18n/en";
import { formatDay } from "../lib/format";
import type { PeriodForm } from "./PeriodFields";

export function periodText(form: PeriodForm, t: Dict): string {
  const point = (day: string, time: string): string => (day ? `${formatDay(day, t)}${time ? `, ${time}` : ""}` : "");
  const from = point(form.fromDay, form.fromTime);
  const to = point(form.toDay, form.toTime);
  if (from && from === to) return from;
  if (from && to) return t.ran.between(from, to);
  return from ? t.ran.from(from) : to ? t.ran.until(to) : t.ran.whole;
}

export function Ran({ parts, changed }: { parts: (string | false)[]; changed: boolean }) {
  const { t } = useApp();
  return (
    <div className="text-sm">
      <h2 className="font-normal text-muted">{t.ran.shown(parts.filter(Boolean).join(", "))}</h2>
      {changed && <p role="status" className="mt-1 text-warn">{t.ran.changed}</p>}
    </div>
  );
}
