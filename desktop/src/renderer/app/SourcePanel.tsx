/** The original line behind a statement: exactly as in the file, beside how it was read. */

import { ChevronLeft, ChevronRight, ScanText, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Badge, Button, ErrorNotice, Facts, Loading, More, Notice } from "../components/basics";
import { describeCode } from "../lib/errors";
import { readableFields } from "../lib/fields";
import { formatMoment } from "../lib/format";
import { useQuery } from "../lib/hooks";
import { PagePicture } from "../screens/Recognise";
import type { SourceLineView } from "../../shared/types";
import { useApp, type SourceRef } from "./context";

export function SourcePanel({ records, at, openCase, onMove, onClose }: {
  records: SourceRef[]; at: number; openCase: string | null;
  onMove: (at: number) => void; onClose: () => void;
}) {
  const { t } = useApp();
  const heading = useRef<HTMLHeadingElement>(null);
  const record = records[at];
  const query = useQuery<SourceLineView[]>(
    "POST", record ? `/cases/${record.case_id}/sources` : null,
    record && { record_type: record.record_type, record_ids: [record.record_id] });
  useEffect(() => heading.current?.focus(), [records]);
  const line = query.data?.[0];
  return (
    <aside
      aria-labelledby="source-title"
      onKeyDown={(event) => { if (event.key === "Escape") onClose(); }}
      className="absolute inset-y-0 right-0 z-10 flex w-[min(26rem,90vw)] animate-slide flex-col border-l border-line
        bg-surface shadow-[-8px_0_24px_rgb(0_0_0/0.12)] xl:static xl:shadow-none"
    >
      <div className="flex items-center justify-between gap-2 border-b border-line py-2 pr-2 pl-4">
        <h2 id="source-title" ref={heading} tabIndex={-1} className="text-lg font-semibold outline-none">
          {t.source.title}
        </h2>
        <div className="flex items-center gap-1">
          {records.length > 1 && (
            <>
              <span className="mr-1 text-sm text-muted">{t.common.page(at + 1, at + 1, records.length)}</span>
              <Button
                look="quiet" small icon={ChevronLeft} disabled={at === 0} onClick={() => onMove(at - 1)}
                aria-label={t.common.previous} title={t.common.previous}
              />
              <Button
                look="quiet" small icon={ChevronRight} disabled={at === records.length - 1}
                onClick={() => onMove(at + 1)} aria-label={t.common.next} title={t.common.next}
              />
            </>
          )}
          <Button look="quiet" small icon={X} onClick={onClose} aria-label={t.source.close} title={t.source.close} />
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
        {query.error !== undefined && <ErrorNotice error={query.error} onRetry={query.reload} />}
        {query.loading && !line && <Loading />}
        {line && <Line key={line.record_id} line={line} foreign={openCase !== null && line.case_id !== openCase} />}
      </div>
    </aside>
  );
}

/** "p. 2" as the readers write it. A single picture has only page 1. */
const pageOf = (place: string | null): number => Number(/\d+/.exec(place ?? "")?.[0] ?? 1);

function Line({ line, foreign }: { line: SourceLineView; foreign: boolean }) {
  const { t } = useApp();
  const [showing, setShowing] = useState(false);
  return (
    <div className="flex flex-col gap-4">
      <div>
        <p className="font-semibold break-words">{line.original_filename}</p>
        <p className="mb-2">
          {line.source_place && `${line.source_place}, `}{t.source.line(line.source_row)}
        </p>
        <Badge tone={line.is_current ? "ok" : "warn"}>
          {line.is_current ? t.source.current : t.source.replaced}
        </Badge>
        {typeof line.ocr_confidence === "number" && (
          <div className="mt-2">
            <Badge tone="warn" icon={ScanText}>{t.ocr.fromScan(line.ocr_confidence)}</Badge>
            {showing ? <div className="mt-2 rounded-md border border-line"><PagePicture evidenceId={line.evidence_id} page={pageOf(line.source_place)} caseId={line.case_id} /></div>
              : <Button small className="mt-2" onClick={() => setShowing(true)}>{t.ocr.showPage}</Button>}
          </div>
        )}
      </div>
      {foreign && <Notice tone="info">{t.source.otherCase}</Notice>}
      {line.corrections.length > 0 && (
        <Notice tone="info" title={t.ocr.corrections}>
          <ul className="list-disc pl-4 text-sm">
            {line.corrections.map((one, index) => (
              <li key={index} className="break-words">
                {t.ocr.correction(one.read_as || t.ocr.unreadable, one.text)}
                <span className="block text-muted">{one.by_name}, {formatMoment(one.at, t)}</span>
              </li>
            ))}
          </ul>
        </Notice>
      )}
      {line.warnings.length > 0 && (
        <Notice tone="warn" title={t.source.warnings}>
          <ul className="list-disc pl-4 text-sm">
            {line.warnings.map((code) => <li key={code}>{describeCode(t.imports.notes, code, t)}</li>)}
          </ul>
        </Notice>
      )}
      <section>
        <h3 className="mb-1.5 font-semibold">{typeof line.ocr_confidence === "number" ? t.source.asInScan : t.source.asInFile}</h3>
        <table className="w-full table-fixed border-collapse text-sm">
          <tbody>
            {line.source_values.map((value, index) => (
              <tr key={index} className="border-y border-line">
                <th scope="row" className="w-2/5 bg-page px-2 py-1.5 text-left align-top font-normal break-words text-muted">
                  {line.source_columns[index]?.trim() || t.source.noColumnName(index + 1)}
                </th>
                <td className="px-2 py-1.5 align-top break-words whitespace-pre-wrap">
                  {value === "" ? <span className="text-muted italic">{t.source.emptyValue}</span> : value}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="text-sm">
        <h3 className="mb-1.5 text-base font-semibold">{t.source.readAs}</h3>
        <Facts narrow items={readableFields(line.fields, t)} />
      </section>
      <section className="text-sm">
        <p className="text-muted">{t.source.sha}</p>
        <p className="font-mono text-[0.8125rem] break-all">{line.source_sha256}</p>
        <More label={t.common.details}>
          <Facts
            narrow
            items={[
              [t.evidence.path, line.relative_path], [t.source.parser, line.parser_version],
              [t.source.importId, line.run_id], [t.source.recordId, line.record_id],
            ]}
          />
        </More>
      </section>
    </div>
  );
}
