import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown } from "lucide-react";
import { useState, type Key, type KeyboardEvent, type ReactNode } from "react";

import { useApp } from "../app/context";
import { Button } from "./basics";

export interface Column<T> {
  head: string;
  cell: (row: T, index: number) => ReactNode;
  right?: boolean;
  /** The heading is only read aloud. */
  quiet?: boolean;
  /** Keeps the text on one line. */
  tight?: boolean;
  /** Makes the heading a button that sorts by this value. */
  sort?: (row: T) => string | number;
}

interface Order { head: string; down: boolean }

const compare = (a: string | number, b: string | number): number =>
  (typeof a === "number" && typeof b === "number" ? a - b
    : String(a).localeCompare(String(b), "en", { numeric: true, sensitivity: "base" }));

/** ``pageSize``: only for rows that are all here. Sorting always covers all of them. */
export function Table<T>({ label, columns, rows, rowKey, pageSize }: {
  label: string; columns: Column<T>[]; rows: readonly T[]; rowKey: (row: T, index: number) => Key; pageSize?: number;
}) {
  const [order, setOrder] = useState<Order | null>(null);
  const [offset, setOffset] = useState(0);
  const value = order && columns.find((one) => one.head === order.head)?.sort;
  const sorted = value ? [...rows].sort((a, b) => compare(value(a), value(b)) * (order.down ? -1 : 1)) : rows;
  const first = offset < rows.length ? offset : 0;
  const shown = pageSize ? sorted.slice(first, first + pageSize) : sorted;
  /** Up, down, and back to the order of the engine. */
  const sortBy = (head: string): void => {
    setOffset(0);
    setOrder((now) => (now?.head !== head ? { head, down: false } : now.down ? null : { head, down: true }));
  };
  const table = (
    <div role="region" aria-label={label} className="relative overflow-x-auto">
      <table className="w-full border-separate border-spacing-0 text-sm">
        <thead>
          <tr className="bg-page">
            {columns.map(({ head, right, quiet, sort }) => (
              <th
                key={head} scope="col"
                aria-sort={value && order?.head === head ? (order.down ? "descending" : "ascending") : undefined}
                className={`border-y border-line px-3 py-2 align-bottom font-semibold ${right ? "text-right" : "text-left"} ${
                  quiet && right ? "sticky right-0 bg-page" : ""}`}
              >
                {sort ? (
                  <button
                    type="button" onClick={() => sortBy(head)}
                    className={`reacts -mx-1.5 inline-flex items-center align-bottom gap-1 rounded px-1.5 font-semibold hover:bg-sunken ${right ? "flex-row-reverse" : "text-left"}`}
                  >
                    {head}<SortMark order={order?.head === head ? order : null} />
                  </button>
                ) : <span className={quiet ? "sr-only" : undefined}>{head}</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((row, index) => (
            <tr key={rowKey(row, index)} className="group hover:bg-page">
              {columns.map(({ head, cell, right, tight, quiet }) => (
                <td
                  key={head}
                  className={`border-b border-line px-3 py-1.5 align-baseline group-last:border-0 ${right ? "text-right" : ""} ${
                    tight || right ? "whitespace-nowrap" : ""} ${
                    quiet && right ? "sticky right-0 bg-surface group-hover:bg-page" : ""}`}
                >
                  {cell(row, index)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
  if (!pageSize) return table;
  return (
    <>
      {table}
      <Pager offset={first} limit={pageSize} shown={shown.length} total={rows.length} onMove={setOffset} />
    </>
  );
}

function SortMark({ order }: { order: Order | null }) {
  const Icon = order === null ? ChevronsUpDown : order.down ? ArrowDown : ArrowUp;
  return <Icon size={14} aria-hidden className={`shrink-0 ${order ? "text-accent" : "text-muted"}`} />;
}

/** ``total`` undefined: the backend only told whether there is more. */
export function Pager({ offset, limit, shown, total, hasMore, onMove }: {
  offset: number; limit: number; shown: number; total?: number; hasMore?: boolean;
  onMove: (offset: number) => void;
}) {
  const { t } = useApp();
  const more = hasMore ?? (total !== undefined && offset + shown < total);
  if (offset === 0 && !more) return null;
  return (
    <div className="flex items-center justify-end gap-3 border-t border-line px-3 py-2 text-sm">
      {total !== undefined && <span>{t.common.page(offset + 1, offset + shown, total)}</span>}
      <Button small icon={ChevronLeft} disabled={offset === 0} onClick={() => onMove(Math.max(0, offset - limit))}>
        {t.common.previous}
      </Button>
      <Button small icon={ChevronRight} disabled={!more} onClick={() => onMove(offset + limit)}>
        {t.common.next}
      </Button>
    </div>
  );
}

/** One tab stop; the arrow keys move between the tabs. */
export function Tabs<T extends string>({ label, tabs, value, onChange }: {
  label: string; tabs: readonly (readonly [T, string])[]; value: T; onChange: (value: T) => void;
}) {
  const move = (event: KeyboardEvent<HTMLDivElement>): void => {
    const at = tabs.findIndex(([key]) => key === value);
    const next = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const index = (next + tabs.length) % tabs.length;
    const chosen = tabs[index];
    if (!chosen) return;
    onChange(chosen[0]);
    (event.currentTarget.children[index] as HTMLElement | undefined)?.focus();
  };
  return (
    <div role="tablist" aria-label={label} onKeyDown={move} className="mb-4 flex flex-wrap gap-x-1 border-b border-line">
      {tabs.map(([key, text]) => (
        <button
          key={key} type="button" role="tab" aria-selected={key === value} tabIndex={key === value ? 0 : -1}
          onClick={() => onChange(key)}
          className={`reacts -mb-px min-h-9 border-b-2 px-3 py-1.5 ${key === value
            ? "border-accent font-semibold text-accent-strong"
            : "border-transparent text-muted hover:border-edge hover:text-ink"}`}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
