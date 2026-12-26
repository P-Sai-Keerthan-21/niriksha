import {
  CircleCheck, CircleX, FileClock, Files, FlaskConical, FolderOpen, FolderPlus, ScanText, Settings,
} from "lucide-react";
import { useState } from "react";

import { useApp, useShell } from "../app/context";
import { Button, Empty, Loaded, PageTitle, Panel } from "../components/basics";
import { CaseStatus } from "../components/CaseStatus";
import { ServiceList } from "../components/Services";
import { Table } from "../components/table";
import { describeCode } from "../lib/errors";
import { formatMoment } from "../lib/format";
import { useQuery } from "../lib/hooks";
import { isSynthetic } from "../lib/synthetic";
import type { Case, Overview } from "../../shared/types";
import { CaseDialog } from "./Cases";

export function Dashboard() {
  const { t } = useApp();
  const { go, session, toast } = useShell();
  const [creating, setCreating] = useState(false);
  const overview = useQuery<Overview>("GET", "/overview");
  const cases = useQuery<Case[]>("GET", "/cases");
  const recent = [...cases.data ?? []].sort((a, b) => Date.parse(b.last_activity_at) - Date.parse(a.last_activity_at));
  const latest = recent.find((one) => one.status === "OPEN");
  const open = (caseId: string): void => go({ screen: "case", caseId, at: { page: "overview" } });
  return (
    <div className="pb-6">
      <PageTitle
        hint={`${t.dashboard.welcome(session.display_name)}, ${t.users.roles[session.role]}`}
        actions={(
          <>
            <Button icon={FolderOpen} onClick={() => go({ screen: "cases" })}>{t.dashboard.allCases}</Button>
            {latest && (
              <Button icon={Files} onClick={() => go({ screen: "case", caseId: latest.id, at: { page: "evidence" } })}>
                {t.dashboard.evidenceOf(latest.crime_number)}
              </Button>
            )}
            <Button look="primary" icon={FolderPlus} onClick={() => setCreating(true)}>{t.cases.create}</Button>
          </>
        )}
      >
        {t.dashboard.title}
      </PageTitle>
      <div className="grid items-start gap-4 @4xl:grid-cols-[5fr_3fr]">
        <div className="flex min-w-0 flex-col gap-4">
          <Loaded of={overview}>{(data) => <ToDo data={data} />}</Loaded>
          <Panel
            title={t.dashboard.recentCases} flush
            hint={recent.some((one) => isSynthetic(one.crime_number)) && (
              <span className="flex items-center gap-1.5"><FlaskConical size={14} aria-hidden className="shrink-0 text-warn" />{t.dashboard.syntheticHint}</span>
            )}
          >
            <Loaded of={cases}>
              {(data) => data.length === 0 ? (
                <div className="p-4 pt-0">
                  <Empty title={t.dashboard.noCases}>{t.dashboard.noCasesHint}</Empty>
                </div>
              ) : (
                <Table
                  label={t.dashboard.recentCases} rowKey={(one) => one.id} rows={recent.slice(0, 8)}
                  columns={[
                    { head: t.cases.crimeNumber, tight: true, cell: (one) => <Button look="link" className="font-semibold" onClick={() => open(one.id)}>{one.crime_number}</Button> },
                    { head: t.cases.status, tight: true, cell: (one) => <CaseStatus status={one.status} /> },
                    { head: t.cases.station, cell: (one) => one.station },
                    { head: t.cases.lastActivity, tight: true, cell: (one) => formatMoment(one.last_activity_at, t) },
                  ]}
                />
              )}
            </Loaded>
          </Panel>
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          <Panel
            title={t.status.label}
            actions={<Button small look="quiet" icon={Settings} aria-label={t.nav.settings} title={t.nav.settings} onClick={() => go({ screen: "settings" })} />}
          >
            <ServiceList />
          </Panel>
          <Panel title={t.dashboard.activity}>
            <Loaded of={overview}>
              {({ recent: entries }) => entries.length === 0 ? <p className="text-muted">{t.dashboard.noActivity}</p> : (
                <ul className="divide-y divide-line text-sm">
                  {entries.map((one) => (
                    <li key={one.seq} className="py-2 first:pt-0 last:pb-0">
                      <p>{describeCode(t.actions, one.action, t, one.action)}{" "}
                        <Button look="link" onClick={() => open(one.case_id)}>{one.crime_number}</Button>
                      </p>
                      <p className="text-muted">
                        {one.actor_name ?? t.audit.system}, {formatMoment(one.occurred_at, t)}
                        {one.outcome !== "SUCCESS" && <> ({describeCode(t.outcomes, one.outcome, t, one.outcome)})</>}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </Loaded>
          </Panel>
        </div>
      </div>
      {creating && (
        <CaseDialog
          onClose={() => setCreating(false)}
          onDone={(one) => {
            toast(t.cases.createdToast(one.crime_number));
            go({ screen: "case", caseId: one.id, at: { page: "evidence" } });
          }}
        />
      )}
    </div>
  );
}

function ToDo({ data }: { data: Overview }) {
  const { t } = useApp();
  const { go } = useShell();
  return (
    <Panel title={t.dashboard.attention} hint={t.dashboard.counts(data.open_cases, data.cases, data.evidence_files)}>
      {data.to_do.length === 0
        ? <p className="flex items-center gap-2"><CircleCheck size={16} aria-hidden className="shrink-0 text-ok" />{t.dashboard.nothingToDo}</p>
        : (
          <>
            <ul className="flex flex-col divide-y divide-line">
              {data.to_do.map((one) => (
                <li key={one.case_id} className="flex items-start gap-x-5 py-1.5 first:pt-0 last:pb-0">
                  <Button
                    look="link" className="font-semibold"
                    onClick={() => go({ screen: "case", caseId: one.case_id, at: { page: "evidence" } })}
                  >
                    {one.crime_number}
                  </Button>
                  <div className="flex min-w-0 flex-wrap gap-x-5 gap-y-1 py-0.5">
                  {one.failed > 0 && <span className="flex items-center gap-2"><CircleX size={16} aria-hidden className="shrink-0 text-bad" />{t.dashboard.failedFiles(one.failed)}</span>}
                  {one.waiting > 0 && <span className="flex items-center gap-2"><FileClock size={16} aria-hidden className="shrink-0 text-warn" />{t.dashboard.waitingFiles(one.waiting)}</span>}
                  {one.unread > 0 && <span className="flex items-center gap-2"><ScanText size={16} aria-hidden className="shrink-0 text-warn" />{t.dashboard.unreadFiles(one.unread)}</span>}
                  </div>
                </li>
              ))}
            </ul>
            {data.to_do.length === 8 && <p className="mt-2 text-sm text-muted">{t.dashboard.moreCases}</p>}
          </>
        )}
    </Panel>
  );
}
