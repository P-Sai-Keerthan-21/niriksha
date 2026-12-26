/** Records over time. A bar or a range of bars can be chosen with the pointer or the keyboard. */

import { useState, type KeyboardEvent, type PointerEvent } from "react";

import { useApp } from "../app/context";
import { bucketsOf, type Bucket } from "../lib/buckets";
import { formatCount, formatDay } from "../lib/format";
import type { DayEvents, EventKind } from "../../shared/types";
import { More } from "./basics";
import { Table } from "./table";

const KINDS: [EventKind, string, string][] = [
  ["CALL", "fill-kind-call", "bg-kind-call"], ["SMS", "fill-kind-sms", "bg-kind-sms"],
  ["SESSION", "fill-kind-session", "bg-kind-session"], ["PAYMENT", "fill-kind-payment", "bg-kind-payment"],
];
const HEIGHT = 100;

export function TimelineChart({ days, onSelect }: {
  days: DayEvents[]; onSelect: (from: string, to: string) => void;
}) {
  const { t } = useApp();
  const { unit, buckets } = bucketsOf(days);
  const [at, setAt] = useState<number | null>(null);
  const [anchor, setAnchor] = useState<number | null>(null);
  if (buckets.length === 0) return null;
  const top = Math.max(...buckets.map((one) => one.total));
  const used = KINDS.filter(([kind]) => days.some((one) => one.kind === kind));
  const [low, high] = at === null ? [-1, -1] : anchor === null ? [at, at] : [Math.min(at, anchor), Math.max(at, anchor)];
  const chosen = buckets.slice(Math.max(low, 0), high + 1);
  const span = (list: Bucket[]): string => {
    const [first] = list;
    const last = list.at(-1);
    if (!first || !last) return "";
    return first.from === last.to ? formatDay(first.from, t) : t.timeline.range(formatDay(first.from, t), formatDay(last.to, t));
  };
  const counted = (list: Bucket[]): string => used.map(([kind]) =>
    [kind, list.reduce((sum, one) => sum + (one.counts[kind] ?? 0), 0)] as const)
    .filter(([, count]) => count > 0).map(([kind, count]) => `${t.timeline.kinds[kind]} ${formatCount(count)}`).join(", ") || t.timeline.nothing;
  const apply = (): void => {
    const [first] = chosen;
    const last = chosen.at(-1);
    if (first && last) onSelect(first.from, last.to);
    setAnchor(null);
  };
  const place = (event: PointerEvent<HTMLElement>): number => {
    const box = event.currentTarget.getBoundingClientRect();
    return Math.max(0, Math.min(buckets.length - 1, Math.floor(((event.clientX - box.left) / box.width) * buckets.length)));
  };
  const key = (event: KeyboardEvent): void => {
    const now = at ?? 0;
    const next = { ArrowRight: now + 1, ArrowLeft: now - 1, Home: 0, End: buckets.length - 1 }[event.key];
    if (next !== undefined) {
      event.preventDefault();
      if (event.shiftKey) setAnchor(anchor ?? now);
      else setAnchor(null);
      setAt(at === null ? 0 : Math.max(0, Math.min(buckets.length - 1, next)));
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      apply();
    }
  };
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 text-sm">
        <ul className="flex flex-wrap gap-x-4 gap-y-1">
          {used.map(([kind, , colour]) => (
            <li key={kind} className="flex items-center gap-1.5">
              <span aria-hidden className={`size-2.5 rounded-xs ${colour}`} />
              {t.timeline.kinds[kind]} <span className="text-muted">{formatCount(days.reduce((sum, one) => sum + (one.kind === kind ? one.count : 0), 0))}</span>
            </li>
          ))}
        </ul>
        <p aria-live="polite" className="min-h-5">
          {at === null ? <span className="text-muted">{t.timeline.chartHint}</span> : <><strong>{span(chosen)}</strong>: {counted(chosen)}</>}
        </p>
      </div>
      <div className="grid grid-cols-[auto_1fr] gap-x-2 text-sm text-muted">
        <div className="flex flex-col justify-between text-right"><span>{formatCount(top)}</span><span>0</span></div>
        <button
          type="button" aria-label={t.timeline.chart[unit]} aria-describedby="chart-help" onKeyDown={key}
          onPointerDown={(event) => { event.currentTarget.setPointerCapture(event.pointerId); setAt(place(event)); setAnchor(place(event)); }}
          onPointerMove={(event) => setAt(place(event))}
          onPointerUp={() => { if (anchor !== null) apply(); }}
          onPointerLeave={() => { if (anchor === null) setAt(null); }}
          onBlur={() => { setAt(null); setAnchor(null); }}
          className="block h-32 w-full touch-none border-b border-edge"
        >
          <svg viewBox={`0 0 ${buckets.length} ${HEIGHT}`} preserveAspectRatio="none" className="block h-full w-full" aria-hidden>
            <line x1={0} x2={buckets.length} y1={HEIGHT / 2} y2={HEIGHT / 2} className="stroke-line" vectorEffect="non-scaling-stroke" />
            {at !== null && <rect x={low} width={high - low + 1} height={HEIGHT} className="fill-accent-soft" />}
            {buckets.map((bucket, index) => {
              let base = HEIGHT;
              return KINDS.map(([kind, fill]) => {
                const count = bucket.counts[kind] ?? 0;
                if (count === 0) return null;
                const height = Math.max((count / top) * HEIGHT, 1.5);
                base -= height;
                return <rect key={`${index}-${kind}`} x={index + 0.12} width={0.76} y={base} height={Math.max(height - 1, 1)} className={fill} />;
              });
            })}
          </svg>
        </button>
        <span />
        <div className="flex justify-between pt-1">
          <span>{formatDay(buckets[0]?.from ?? "", t)}</span><span>{formatDay(buckets.at(-1)?.to ?? "", t)}</span>
        </div>
      </div>
      <p id="chart-help" className="sr-only">{t.timeline.chartKeys}</p>
      <div className="text-sm">
        <More label={t.timeline.asTable}>
          <Table
            label={t.timeline.chart[unit]} rows={buckets.filter((one) => one.total > 0)} rowKey={(one) => one.from}
            columns={[
              { head: t.search.day, tight: true, cell: (one) => span([one]) },
              ...used.map(([kind]) => ({ head: t.timeline.kinds[kind], right: true, cell: (one: Bucket) => formatCount(one.counts[kind] ?? 0) })),
            ]}
          />
        </More>
      </div>
    </div>
  );
}
