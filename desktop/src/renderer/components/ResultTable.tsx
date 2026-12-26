/** The results of one search, the same in the search forms and in an answer. */

import type { ReactNode } from "react";

import { useApp, useCase } from "../app/context";
import { describeCode } from "../lib/errors";
import { formatCount, formatDay, formatDuration, formatMoment } from "../lib/format";
import type {
  Call, CallFilter, Contact, DayCount, ImportQuality, NumberSummary, QueryResult, RecordReference,
  SharedNumber, Uuid,
} from "../../shared/types";
import { Button, Facts } from "./basics";
import { Phone, Sources } from "./evidence";
import { Table, type Column } from "./table";

type Show = (filter: CallFilter) => void;

export interface Selection {
  ids: ReadonlySet<Uuid>;
  onChange: (ids: ReadonlySet<Uuid>) => void;
}

interface RecordRow {
  record_id: Uuid;
  original_filename: string;
  source_row: number;
  source_values: string[];
}

/** The backend names the search; the type of its results follows from that. */
export function ResultTable({ result, onShowCalls, selection }: {
  result: QueryResult<unknown>; onShowCalls: Show; selection?: Selection | undefined;
}) {
  switch (result.query) {
    case "CALLS": return <Calls rows={result.results as Call[]} selection={selection} />;
    case "CONTACTS": return <Contacts rows={result.results as Contact[]} onShow={onShowCalls} />;
    case "DAYS": return <Days rows={result.results as DayCount[]} onShow={onShowCalls} />;
    case "SHARED_NUMBERS": return <Shared rows={result.results as SharedNumber[]} onShow={onShowCalls} />;
    case "NUMBER_SUMMARY": {
      const [one] = result.results as NumberSummary[];
      return one ? <Summary one={one} filter={result.filter} onShow={onShowCalls} /> : null;
    }
    case "IMPORT_QUALITY": {
      const [one] = result.results as ImportQuality[];
      return one ? <Quality one={one} /> : null;
    }
    case "RECORD_SOURCES": return <Records rows={result.results as RecordRow[]} />;
  }
}

function useCallColumns(selection?: Selection): Column<Call>[] {
  const { t } = useApp();
  const { caseId } = useCase();
  const lines = (records: RecordReference[]) =>
    records.map((one) => ({ ...one, record_type: "CDR" as const, case_id: caseId }));
  return [
    ...(selection ? [{
      head: t.evidence.selectColumn, quiet: true,
      cell: (call: Call) => (
        <input
          type="checkbox" className="mt-1 size-4"
          checked={call.records.some((one) => selection.ids.has(one.record_id))}
          aria-label={t.ask.selectRecord(formatMoment(call.started_at, t))}
          onChange={(event) => {
            const next = new Set(selection.ids);
            for (const one of call.records) {
              if (event.target.checked) next.add(one.record_id);
              else next.delete(one.record_id);
            }
            selection.onChange(next);
          }}
        />
      ),
    }] : []),
    { head: t.search.start, tight: true, cell: (call) => formatMoment(call.started_at, t, true) },
    { head: t.search.caller, tight: true, cell: (call) => <Phone value={call.calling_number} /> },
    { head: t.search.called, tight: true, cell: (call) => <Phone value={call.called_number} /> },
    {
      head: t.search.kind,
      cell: (call) => [
        describeCode(t.search.kinds, call.kind, t, call.kind),
        call.direction && describeCode(t.search.directions, call.direction, t, call.direction),
      ].filter(Boolean).join(", "),
    },
    {
      head: t.search.duration, right: true,
      cell: (call) => (call.duration_seconds === null ? "–" : formatDuration(call.duration_seconds, t)),
    },
    { head: t.search.lines, cell: (call) => <Sources lines={lines(call.records)} total={call.record_count} /> },
  ];
}

function Calls({ rows, selection }: { rows: Call[]; selection?: Selection | undefined }) {
  const { t } = useApp();
  return (
    <Table
      label={t.search.tabs.CALLS} rows={rows} columns={useCallColumns(selection)}
      rowKey={(call, index) => call.records[0]?.record_id ?? index}
    />
  );
}

function ShowCalls({ filter, what, onShow }: {
  filter: CallFilter | null | undefined; what: string; onShow: Show;
}) {
  const { t } = useApp();
  if (!filter) return null;
  return <Button small aria-label={t.search.showCallsOf(what)} onClick={() => onShow(filter)}>{t.search.showCalls}</Button>;
}

function Contacts({ rows, onShow }: { rows: Contact[]; onShow: Show }) {
  const { t } = useApp();
  return (
    <Table
      label={t.search.tabs.CONTACTS} rows={rows} rowKey={(one) => one.contact}
      columns={[
        { head: t.search.number, tight: true, cell: (one) => <Phone value={one.contact} /> },
        { head: t.search.calls, right: true, cell: (one) => <strong>{formatCount(one.calls)}</strong> },
        { head: t.search.incoming, right: true, cell: (one) => formatCount(one.incoming) },
        { head: t.search.outgoing, right: true, cell: (one) => formatCount(one.outgoing) },
        { head: t.search.totalDuration, right: true, cell: (one) => formatDuration(one.total_duration_seconds, t) },
        { head: t.search.first, tight: true, cell: (one) => formatMoment(one.first_at, t) },
        { head: t.search.last, tight: true, cell: (one) => formatMoment(one.last_at, t) },
        {
          head: t.search.showCalls, quiet: true, right: true,
          cell: (one) => <ShowCalls filter={one.supporting_filter} what={one.contact} onShow={onShow} />,
        },
      ]}
    />
  );
}

function Days({ rows, onShow }: { rows: DayCount[]; onShow: Show }) {
  const { t } = useApp();
  const directed = rows.some((one) => one.incoming !== null);
  return (
    <Table
      label={t.search.tabs.DAYS} rows={rows} rowKey={(one) => one.day}
      columns={[
        { head: t.search.day, tight: true, cell: (one) => formatDay(one.day, t) },
        { head: t.search.calls, right: true, cell: (one) => <strong>{formatCount(one.calls)}</strong> },
        ...(directed ? [
          { head: t.search.incoming, right: true, cell: (one: DayCount) => formatCount(one.incoming ?? 0) },
          { head: t.search.outgoing, right: true, cell: (one: DayCount) => formatCount(one.outgoing ?? 0) },
        ] : []),
        { head: t.search.totalDuration, right: true, cell: (one) => formatDuration(one.total_duration_seconds, t) },
        { head: t.search.first, tight: true, cell: (one) => formatMoment(one.first_at, t) },
        { head: t.search.last, tight: true, cell: (one) => formatMoment(one.last_at, t) },
        {
          head: t.search.showCalls, quiet: true, right: true,
          cell: (one) => <ShowCalls filter={one.supporting_filter} what={formatDay(one.day, t)} onShow={onShow} />,
        },
      ]}
    />
  );
}

function Shared({ rows, onShow }: { rows: SharedNumber[]; onShow: Show }) {
  const { t } = useApp();
  return (
    <Table
      label={t.search.tabs.SHARED_NUMBERS} rows={rows} rowKey={(one) => one.number}
      columns={[
        { head: t.search.number, tight: true, cell: (one) => <Phone value={one.number} /> },
        { head: t.search.fileCount, right: true, cell: (one) => <strong>{formatCount(one.file_count)}</strong> },
        { head: t.search.records, right: true, cell: (one) => formatCount(one.records) },
        {
          head: t.documents.files,
          cell: (one) => (
            <ul className="flex flex-col gap-1">
              {one.files.map((file) => (
                <li key={file.evidence_id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
                  <span className="break-words">
                    {file.original_filename}{" "}
                    <span className="text-muted">({t.search.records}: {formatCount(file.records)})</span>
                  </span>
                  <ShowCalls
                    filter={file.supporting_filter} what={`${one.number}, ${file.original_filename}`} onShow={onShow}
                  />
                </li>
              ))}
            </ul>
          ),
        },
      ]}
    />
  );
}

function Summary({ one, filter, onShow }: { one: NumberSummary; filter: CallFilter | null; onShow: Show }) {
  const { t } = useApp();
  const columns = useCallColumns();
  const ends = [one.first_call, one.last_call].filter((call): call is Call => call !== null);
  const counts: [string, ReactNode][] = [
    [t.search.calls, <strong key="calls">{formatCount(one.calls)}</strong>],
    [t.search.incoming, formatCount(one.incoming)], [t.search.outgoing, formatCount(one.outgoing)],
    [t.search.selfCalls, one.self_calls > 0 ? formatCount(one.self_calls) : null],
    [t.search.totalDuration, formatDuration(one.total_duration_seconds, t)],
  ];
  return (
    <div className="flex flex-col gap-4 py-3">
      <div className="flex flex-wrap items-start justify-between gap-4 px-4">
        <div className="grid gap-x-12 gap-y-1.5 @2xl:grid-cols-2">
          <Facts items={counts} />
          <Facts
            items={[
              [t.search.voice, formatCount(one.voice)], [t.search.sms, formatCount(one.sms)],
              [t.search.unknownKind, formatCount(one.unknown_kind)], [t.search.contacts, formatCount(one.contacts)],
              [t.search.activeDays, formatCount(one.active_days)],
            ]}
          />
        </div>
        <ShowCalls filter={filter} what={filter?.number ?? ""} onShow={onShow} />
      </div>
      {ends.length > 0 && (
        <div>
          <h3 className="px-4 pb-1.5 font-semibold">{t.search.firstAndLast}</h3>
          <Table label={t.search.firstAndLast} rows={ends} columns={columns} rowKey={(_call, index) => index} />
        </div>
      )}
    </div>
  );
}

function Quality({ one }: { one: ImportQuality }) {
  const { t } = useApp();
  const names = Object.keys(t.search.quality) as (keyof typeof t.search.quality)[];
  return (
    <div className="flex flex-col gap-5 p-4">
      <Facts items={names.map((name) => [t.search.quality[name], formatCount(one[name])])} />
      <CodeCounts title={t.imports.whyRejected} counts={one.reject_reasons} texts={t.imports.rejects} />
      <CodeCounts title={t.imports.warnings} hint={t.imports.warningsHint} counts={one.warnings} texts={t.imports.notes} />
    </div>
  );
}

/** How often each reason occurred, in words. */
export function CodeCounts({ title, hint, counts, texts }: {
  title: string; hint?: string; counts: Record<string, number>; texts: Record<string, string>;
}) {
  const { t } = useApp();
  const rows = Object.entries(counts);
  if (rows.length === 0) return null;
  return (
    <section>
      <h3 className="font-semibold">{title}</h3>
      {hint && <p className="text-sm text-muted">{hint}</p>}
      <ul className="mt-1.5 divide-y divide-line border-y border-line text-sm">
        {rows.map(([code, count]) => (
          <li key={code} className="flex justify-between gap-6 py-1.5">
            <span className="max-w-[75ch]">{describeCode(texts, code, t)}</span>
            <span className="font-semibold">{formatCount(count)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Records({ rows }: { rows: RecordRow[] }) {
  const { t } = useApp();
  const { caseId } = useCase();
  const lines = rows.map((one) => ({ ...one, record_type: "CDR" as const, case_id: caseId }));
  return (
    <Table
      label={t.source.title} rows={lines} rowKey={(one) => one.record_id}
      columns={[
        { head: t.search.lines, cell: (one) => <Sources lines={[one]} /> },
        { head: t.source.asInFile, cell: (one) => <span className="break-words">{one.source_values.join(" | ")}</span> },
      ]}
    />
  );
}
