import { useState } from "react";

import { useApp, useCase } from "../app/context";
import { Badge, ErrorNotice, Facts, Loading, More, Notice } from "../components/basics";
import { Dialog } from "../components/Dialog";
import { CodeCounts } from "../components/ResultTable";
import { Pager, Table } from "../components/table";
import { query as params } from "../lib/api";
import { describeCode, lookup } from "../lib/errors";
import { fieldName } from "../lib/fields";
import { formatCount, formatMoment } from "../lib/format";
import { useQuery } from "../lib/hooks";
import type { ImportSummary, RejectedLine } from "../../shared/types";

const PAGE = 25;

export function ImportResult({ run, onClose }: { run: ImportSummary; onClose: () => void }) {
  const { t } = useApp();
  const failed = run.status === "FAILED";
  return (
    <Dialog size="wide" title={`${t.imports.title}: ${run.original_filename}`} onClose={onClose}>
      <div className="flex flex-col gap-5">
        {failed ? (
          <Notice tone="bad" title={t.imports.whyFailed}>
            <p>{describeCode(t.imports.failures, run.failure_code, t)}</p>
            {run.failure_fields.length > 0 && (
              <p>{t.imports.fields} {run.failure_fields.map((name) => fieldName(name, t)).join(", ")}</p>
            )}
          </Notice>
        ) : (
          <div>
            <dl className="flex flex-wrap gap-x-10 gap-y-2">
              {([
                [t.imports.read, run.rows_read], [t.imports.imported, run.rows_imported],
                [t.imports.rejected, run.rows_rejected], [t.imports.duplicates, run.rows_duplicate],
              ] as const).map(([name, value]) => (
                <div key={name} className="flex flex-col-reverse">
                  <dt className="text-sm text-muted">{name}</dt>
                  <dd className="text-xl font-semibold">{formatCount(value)}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-2 text-sm text-muted">{t.imports.adds}</p>
          </div>
        )}
        {run.superseded_by && <div><Badge tone="warn">{t.imports.superseded}</Badge></div>}
        <CodeCounts title={t.imports.whyRejected} counts={run.reject_reasons} texts={t.imports.rejects} />
        <CodeCounts title={t.imports.warnings} hint={t.imports.warningsHint} counts={run.warnings} texts={t.imports.notes} />
        {run.rows_rejected + run.rows_duplicate > 0 && <RejectedLines run={run} />}
        <More label={t.common.details}>
          <Facts
            items={[
              [t.evidence.category, lookup(t.evidence.categories, run.record_type) ?? run.record_type],
              [t.imports.finished, formatMoment(run.finished_at, t)],
              [t.imports.headerRow, run.header_row], [t.imports.parser, run.parser_version],
              [t.evidence.path, run.relative_path],
              [t.source.sha, <span key="h" className="font-mono text-sm break-all">{run.source_sha256}</span>],
              [t.imports.runId, run.id],
            ]}
          />
        </More>
      </div>
    </Dialog>
  );
}

function RejectedLines({ run }: { run: ImportSummary }) {
  const { t } = useApp();
  const { caseId } = useCase();
  const [offset, setOffset] = useState(0);
  const total = run.rows_rejected + run.rows_duplicate;
  const lines = useQuery<RejectedLine[]>(
    "GET", `/cases/${caseId}/imports/${run.id}/rejects${params({ limit: PAGE, offset })}`, undefined, true);
  return (
    <section>
      <h3 className="mb-1.5 font-semibold">{t.imports.lines}</h3>
      <ErrorNotice error={lines.error} onRetry={lines.reload} />
      {!lines.data && lines.loading && <Loading />}
      {lines.data && (
        <div className="rounded-md border border-line">
          <Table
            label={t.imports.lines} rows={lines.data} rowKey={(line) => line.source_row}
            columns={[
              { head: t.imports.line, right: true, cell: (line) => formatCount(line.source_row) },
              {
                head: t.imports.reason,
                cell: (line) => (
                  <>
                    {describeCode(t.imports.rejects, line.reason, t)}
                    {line.duplicate_of !== null && ` ${t.imports.duplicateOf(line.duplicate_of)}.`}
                  </>
                ),
              },
              { head: t.imports.column, cell: (line) => (line.field ? fieldName(line.field, t) : "–") },
            ]}
          />
          <Pager offset={offset} limit={PAGE} shown={lines.data.length} total={total} onMove={setOffset} />
        </div>
      )}
    </section>
  );
}
