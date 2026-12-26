import { Download, ShieldCheck } from "lucide-react";
import { useState } from "react";

import { useApp } from "../app/context";
import { Badge, Button, Empty, ErrorNotice, Facts, Loaded, Notice, PageTitle, Panel } from "../components/basics";
import { SelectField } from "../components/form";
import { Pager, Table } from "../components/table";
import { get, post, query as params } from "../lib/api";
import { describeCode } from "../lib/errors";
import { formatCount, formatMoment } from "../lib/format";
import { useAction, useQuery } from "../lib/hooks";
import type { AuditCheck, AuditExport, AuditPage } from "../../shared/types";

const PAGE = 50;
const OUTCOMES = ["SUCCESS", "DENIED", "FAILED"] as const;

export function Audit() {
  const { t } = useApp();
  const [action, setAction] = useState("");
  const [outcome, setOutcome] = useState<"" | (typeof OUTCOMES)[number]>("");
  const [offset, setOffset] = useState(0);
  const page = useQuery<AuditPage>("GET", `/admin/audit${params({ limit: PAGE, offset, action, outcome })}`, undefined, true);
  const [check, setCheck] = useState<AuditCheck | null>(null);
  const [file, setFile] = useState<AuditExport | null>(null);
  const checking = useAction();
  const exporting = useAction();
  const name = (one: string): string => describeCode(t.actions, one, t, one);
  return (
    <div className="pb-6">
      <PageTitle
        hint={t.audit.intro}
        actions={(
          <>
            <Button icon={ShieldCheck} busy={checking.busy} onClick={() => void checking.run(async () => setCheck(await get<AuditCheck>("/admin/audit/verify")))}>
              {t.audit.verify}
            </Button>
            <Button icon={Download} busy={exporting.busy} onClick={() => void exporting.run(async () => setFile(await post<AuditExport>("/admin/audit/export")))}>
              {t.audit.export}
            </Button>
          </>
        )}
      >
        {t.audit.title}
      </PageTitle>
      <div className="flex flex-col gap-4">
        <ErrorNotice error={checking.error ?? exporting.error} />
        {check && (
          <Notice tone={check.intact ? "ok" : "bad"}>
            {check.intact ? t.audit.intact(check.checked) : t.audit.broken(check.first_problem === null ? "–" : formatCount(check.first_problem))}
          </Notice>
        )}
        {file && (
          <Notice tone={file.intact ? "ok" : "bad"} title={t.audit.exported(file.events)}>
            {!file.intact && <p>{t.audit.exportBroken}</p>}
            <div className="mt-1 text-sm">
              <Facts items={[[t.audit.exportPath, <span key="p" className="break-all">{file.path}</span>], [t.source.sha, <span key="h" className="font-mono break-all">{file.sha256}</span>]]} />
            </div>
          </Notice>
        )}
        <div className="flex flex-wrap gap-3">
          <SelectField
            className="w-80" label={t.audit.action} value={action} onChange={(value) => { setAction(value); setOffset(0); }}
            options={[["", t.audit.anyAction], ...[...(page.data?.actions ?? (action ? [action] : []))]
              .map((one) => [one, name(one)] as const).sort((a, b) => a[1].localeCompare(b[1]))]}
          />
          <SelectField
            className="w-56" label={t.audit.outcome} value={outcome} onChange={(value) => { setOutcome(value); setOffset(0); }}
            options={[["", t.audit.anyOutcome], ...OUTCOMES.map((one) => [one, t.outcomes[one] ?? one] as const)]}
          />
        </div>
        <Loaded of={page}>
          {(data) => data.events.length === 0 ? <Empty title={t.audit.empty}>{t.audit.emptyHint}</Empty> : (
            <Panel flush>
              <Table
                label={t.audit.title} rows={data.events} rowKey={(one) => one.seq}
                columns={[
                  { head: t.audit.number, right: true, cell: (one) => formatCount(one.seq) },
                  { head: t.audit.when, tight: true, cell: (one) => formatMoment(one.occurred_at, t, true) },
                  { head: t.audit.who, cell: (one) => one.actor_name ?? t.audit.system },
                  { head: t.audit.action, cell: (one) => name(one.action) },
                  {
                    head: t.audit.outcome, tight: true,
                    cell: (one) => (
                      <Badge tone={one.outcome === "SUCCESS" ? "ok" : one.outcome === "DENIED" ? "warn" : "bad"}>
                        {describeCode(t.outcomes, one.outcome, t, one.outcome)}
                      </Badge>
                    ),
                  },
                  { head: t.audit.computer, cell: (one) => one.computer_name },
                ]}
              />
              <Pager offset={offset} limit={PAGE} shown={data.events.length} total={data.total} onMove={setOffset} />
            </Panel>
          )}
        </Loaded>
      </div>
    </div>
  );
}
