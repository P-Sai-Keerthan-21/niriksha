import { useApp } from "../app/context";
import type { FormErrors, SearchForm } from "../lib/search";
import { TextField, TimeField } from "./form";

export type PeriodForm = Pick<SearchForm, "fromDay" | "fromTime" | "toDay" | "toTime">;

export function PeriodFields({ form, errors, set }: {
  form: PeriodForm; errors: FormErrors; set: (values: Partial<PeriodForm>) => void;
}) {
  const { t } = useApp();
  const message = (name: keyof PeriodForm): string | undefined =>
    errors[name] && t.search.errors[errors[name]];
  return (
    <>
      <div className="flex gap-2">
        <TextField
          className="w-40" label={t.search.from} type="date" value={form.fromDay} error={message("fromDay")}
          onChange={(fromDay) => set({ fromDay })}
        />
        <TimeField
          className="w-24" label={t.search.time} name={t.search.timeOf(t.search.from)} error={message("fromTime")}
          value={form.fromTime} onChange={(fromTime) => set({ fromTime })}
        />
      </div>
      <div className="flex gap-2">
        <TextField
          className="w-40" label={t.search.to} type="date" value={form.toDay} error={message("toDay")}
          onChange={(toDay) => set({ toDay })}
        />
        <TimeField
          className="w-24" label={t.search.time} name={t.search.timeOf(t.search.to)} error={message("toTime")}
          value={form.toTime} onChange={(toTime) => set({ toTime })}
        />
      </div>
    </>
  );
}
