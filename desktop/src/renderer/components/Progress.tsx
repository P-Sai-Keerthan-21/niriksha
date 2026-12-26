/** Running work, as the engine reports it. A percentage only where the engine knows the total. */

import { Check, LoaderCircle } from "lucide-react";
import { useState } from "react";

import { useApp } from "../app/context";
import { describeCode, lookup } from "../lib/errors";
import { formatCount } from "../lib/format";
import { usePolling } from "../lib/hooks";
import type { Activity, Uuid, Work } from "../../shared/types";

/** The running work of one kind in this case, while ``on``. */
export function useActivity(caseId: Uuid, work: Work, on: boolean, target?: Uuid): Activity | undefined {
  const seen = usePolling<Activity[]>(on ? `/cases/${caseId}/activity` : null, 500);
  return seen.data?.find((one) => one.work === work && (target === undefined || one.target_id === target));
}

export function Bar({ done, total, label }: { done: number; total: number | null; label: string }) {
  const known = total !== null && total > 0;
  return (
    <div
      role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={known ? total : undefined}
      aria-valuenow={known ? done : undefined} className="h-1.5 w-full overflow-hidden rounded-full bg-line"
    >
      {known
        ? <svg className="block h-full w-full" preserveAspectRatio="none" viewBox="0 0 100 1" aria-hidden><rect width={(100 * done) / total} height="1" className="fill-accent" /></svg>
        : <span className="block h-full w-1/3 animate-unknown rounded-full bg-accent" />}
    </div>
  );
}

/** Step, count and time of one running work. */
export function WorkProgress({ activity }: { activity: Activity | undefined }) {
  const { t } = useApp();
  const step = activity ? describeCode(t.progress.steps, activity.step, t) : t.progress.starting;
  const { done, total } = activity ?? { done: 0, total: null };
  const unit = lookup(t.progress.units, activity?.work);
  return (
    <div className="flex flex-col gap-1.5">
      <p className="flex flex-wrap justify-between gap-x-4 text-sm">
        <span role="status">{step}</span>
        <span className="text-muted">
          {total !== null ? `${t.progress.of(formatCount(done), formatCount(total))}${unit ? ` ${unit}` : ""} (${Math.floor((100 * done) / Math.max(total, 1))}%)`
            : done > 0 ? `${formatCount(done)}${unit ? ` ${unit}` : ""}` : ""}
        </span>
      </p>
      <Bar done={done} total={total} label={step} />
    </div>
  );
}

/** The steps that were really seen, the running one last. Nothing is shown in advance. */
export function StepList({ activity }: { activity: Activity | undefined }) {
  const { t } = useApp();
  const [seen, setSeen] = useState<readonly string[]>([]);
  const step = activity?.step;
  if (step && !seen.includes(step)) setSeen([...seen, step]);
  return (
    <ol className="flex flex-col gap-1 text-sm" aria-live="polite">
      {seen.length === 0 && (
        <li className="flex items-center gap-2"><LoaderCircle size={15} aria-hidden className="animate-spin text-accent" />{t.progress.starting}</li>
      )}
      {seen.map((one) => {
        const running = one === (step ?? seen.at(-1));
        return (
          <li key={one} className={`flex animate-appear items-center gap-2 ${running ? "" : "text-muted"}`}>
            {running ? <LoaderCircle size={15} aria-hidden className="shrink-0 animate-spin text-accent" /> : <Check size={15} aria-hidden className="shrink-0 text-ok" />}
            {describeCode(t.progress.question, one, t)}
          </li>
        );
      })}
    </ol>
  );
}
