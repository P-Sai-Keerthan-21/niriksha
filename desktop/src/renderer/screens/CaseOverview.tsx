import { FileClock, FolderClosed, FolderOpen, Pencil, UserPlus } from "lucide-react";
import { useState, type ReactNode } from "react";

import { useApp, useCase, useShell } from "../app/context";
import { Badge, Button, ErrorNotice, Facts, Loaded, More, PageTitle, Panel } from "../components/basics";
import { Confirm, Dialog } from "../components/Dialog";
import { Limitations, Sources } from "../components/evidence";
import { SelectField } from "../components/form";
import { Pager, Table } from "../components/table";
import { post, query as params } from "../lib/api";
import { describeCode } from "../lib/errors";
import { formatCount, formatDay, formatMoment, readableDates, splitMoment } from "../lib/format";
import { needsAttention } from "../lib/files";
import { useAction, useQuery } from "../lib/hooks";
import type { Assignment, Case, CaseDocument, CaseSummary, Colleague, HistoryEntry, Step } from "../../shared/types";
import { CaseDialog } from "./Cases";
import { FileStatus } from "./Evidence";
import { LeadList } from "./Leads";

export function CaseOverview({ one, reload }: { one: Case; reload: () => void }) {
  const { t } = useApp();
  const { session, toast } = useShell();
  const { caseId } = useCase();
  const [open, setOpen] = useState<"edit" | "status" | null>(null);
  const action = useAction();
  const summary = useQuery<CaseSummary>("GET", `/cases/${caseId}/summary`);
  const owner = one.owner_id === session.user_id;
  const closed = one.status === "CLOSED";
  return (
    <div className="pb-6">
      <PageTitle
        actions={owner && (
          <>
            <Button icon={Pencil} onClick={() => setOpen("edit")}>{t.cases.edit}</Button>
            <Button icon={closed ? FolderOpen : FolderClosed} onClick={() => { action.clear(); setOpen("status"); }}>
              {closed ? t.cases.reopen : t.cases.close}
            </Button>
          </>
        )}
      >
        {t.nav.overview}
      </PageTitle>
      <div className="grid items-start gap-4 @5xl:grid-cols-[2fr_1fr]">
        <div className="flex min-w-0 flex-col gap-4">
          <Loaded of={summary}>{(data) => <Summary data={data} />}</Loaded>
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          <Panel title={t.cases.details}>
            <p className="mb-3 whitespace-pre-wrap">{one.description || <span className="text-muted">{t.cases.noDescription}</span>}</p>
            <div className="text-sm">
              <Facts
                items={[
                  [t.cases.incidentDate, formatDay(one.incident_date, t)], [t.cases.station, one.station],
                  [t.cases.district, one.district], [t.cases.created, formatMoment(one.created_at, t)],
                  [t.cases.lastActivity, formatMoment(one.last_activity_at, t)],
                ]}
              />
            </div>
          </Panel>
          <People owner={owner} />
          <History />
        </div>
      </div>
      {open === "edit" && (
        <CaseDialog
          existing={one} onClose={() => setOpen(null)}
          onDone={(changed) => {
            setOpen(null);
            toast(changed === one ? t.cases.nothingChanged : t.cases.savedToast);
            reload();
          }}
        />
      )}
      {open === "status" && (
        <Confirm
          title={closed ? `${t.cases.reopen}?` : t.cases.closeTitle} text={t.cases.closeText}
          submit={closed ? t.cases.reopen : t.cases.close} action={action} onClose={() => setOpen(null)}
          onConfirm={() => void action.run(async () => {
            await post(`/cases/${one.id}/status`, { status: closed ? "OPEN" : "CLOSED" });
            setOpen(null);
            toast(closed ? t.cases.reopenedToast : t.cases.closedToast);
            reload();
          })}
        />
      )}
    </div>
  );
}

/** Files, records, leads, links and documents of the case, each with the way to them. */
function Glance({ data }: { data: CaseSummary }) {
  const { t } = useApp();
  const { caseId, goTo } = useCase();
  const documents = useQuery<CaseDocument[]>("GET", `/cases/${caseId}/documents`);
  const kinds = Object.entries(data.counts).filter(([, count]) => count > 0);
  const imported = data.files.filter((one) => one.processing_status === "PROCESSED").length;
  const open = data.files.filter(needsAttention).length;
  const drafts = documents.data?.filter((one) => one.status === "DRAFT").length ?? 0;
  // Days only: a payment may have no clock time.
  const dayOf = (moment: string): string => formatDay(splitMoment(moment)?.day ?? moment, t);
  const items: [string, ReactNode][] = [
    [t.nav.evidence, (
      <span key="e" className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <Button look="link" onClick={() => goTo({ page: "evidence" })}>{t.cases.importedOf(imported, data.files.length)}</Button>
        {open > 0 && <span className="flex items-center gap-1.5"><FileClock size={15} aria-hidden className="shrink-0 text-warn" />{t.cases.needAttention(open)}</span>}
      </span>
    )],
    [t.cases.records, kinds.length > 0 && (
      <span key="r" className="flex flex-wrap gap-x-5">
        {kinds.map(([kind, count]) => (
          <span key={kind}>{describeCode(t.evidence.categories, kind, t, kind)}: <strong className="font-semibold">{formatCount(count)}</strong></span>
        ))}
      </span>
    )],
    [t.nav.leads, data.leads.length === 0 ? t.leads.none
      : <Button key="l" look="link" onClick={() => goTo({ page: "leads" })}>{t.cases.leadCount(data.leads.length)}</Button>],
    [t.numbers.tabs.links, data.links.length > 0
      && <Button key="o" look="link" onClick={() => goTo({ page: "numbers", links: true })}>{t.cases.linkCount(data.links.length)}</Button>],
    [t.documents.title, documents.data && (
      <Button key="d" look="link" onClick={() => goTo({ page: "documents" })}>{t.cases.documentsOf(documents.data.length, drafts)}</Button>
    )],
  ];
  return (
    <Panel
      title={t.cases.glance}
      hint={data.first_at && data.last_at ? t.cases.covered(dayOf(data.first_at), dayOf(data.last_at)) : t.cases.noRecords}
    >
      <Facts items={items.filter(([, value]) => value !== false)} />
      <ErrorNotice error={documents.error} />
    </Panel>
  );
}

function Summary({ data }: { data: CaseSummary }) {
  const { t } = useApp();
  const { goTo } = useCase();
  const categoryOf = (file: CaseSummary["files"][number]): string =>
    (file.category ? describeCode(t.evidence.categories, file.category, t, file.category) : t.common.notStated);
  return (
    <div className="flex flex-col gap-4">
      <Glance data={data} />
      <NextSteps steps={data.next_steps} />
      {(data.leads.length > 0 || data.links.length > 0) && (
        <Panel
          title={t.leads.title} hint={t.leads.intro} flush
          actions={(
            <>
              <Button small onClick={() => goTo({ page: "leads" })}>{t.cases.leadCount(data.leads.length)}</Button>
              {data.links.length > 0 && (
                <Button small onClick={() => goTo({ page: "numbers", links: true })}>{t.cases.linkCount(data.links.length)}</Button>
              )}
            </>
          )}
        >
          <LeadList leads={data.leads.slice(0, 4)} />
        </Panel>
      )}
      {data.files.length > 0 && (
        <Panel
          title={t.cases.summary} flush
          actions={<Button small onClick={() => goTo({ page: "evidence" })}>{t.nav.evidence}</Button>}
        >
          <Table
            label={t.documents.files} rows={data.files} rowKey={(file) => file.evidence_id} pageSize={25}
            columns={[
              { head: t.evidence.name, sort: (file) => file.original_filename, cell: (file) => <span className="inline-block max-w-80 break-words">{file.original_filename}</span> },
              { head: t.evidence.category, sort: categoryOf, cell: categoryOf },
              { head: t.evidence.status, sort: (file) => file.processing_status, cell: (file) => <FileStatus status={file.processing_status} category={file.category} /> },
              { head: t.imports.imported, right: true, sort: (file) => file.rows_imported, cell: (file) => formatCount(file.rows_imported) },
              { head: t.imports.rejected, right: true, sort: (file) => file.rows_rejected, cell: (file) => formatCount(file.rows_rejected) },
            ]}
          />
        </Panel>
      )}
      <Limitations items={data.limitations} />
    </div>
  );
}

const FIRST_STEPS = 5;

function NextSteps({ steps }: { steps: Step[] }) {
  const { t } = useApp();
  const row = (step: Step) => <StepRow key={`${step.code} ${step.subject}`} step={step} />;
  return (
    <Panel title={t.cases.guidance} hint={t.cases.guidanceHint}>
      {steps.length === 0 ? <p className="text-muted">{t.cases.noGuidance}</p> : (
        <>
          <ul className="divide-y divide-line">{steps.slice(0, FIRST_STEPS).map(row)}</ul>
          {steps.length > FIRST_STEPS && (
            <More label={t.common.more(steps.length - FIRST_STEPS)}>
              <ul className="divide-y divide-line">{steps.slice(FIRST_STEPS).map(row)}</ul>
            </More>
          )}
        </>
      )}
    </Panel>
  );
}

function StepRow({ step }: { step: Step }) {
  const { t, language } = useApp();
  const { goTo } = useCase();
  const { template } = step;
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 py-2.5">
      <div className="min-w-0 flex-1 basis-80">
        <p className="mb-1 max-w-[75ch]">{readableDates(language === "ta" ? step.text_ta : step.text_en, t)}</p>
        {step.records.length > 0 && <Sources lines={step.records} />}
      </div>
      {template && (
        <Button small onClick={() => goTo({ page: "documents", template })}>{t.cases.prepareLetter}</Button>
      )}
      {step.code === "IMPORT_FILE" && (
        <Button small onClick={() => goTo({ page: "evidence" })}>{t.nav.evidence}</Button>
      )}
    </li>
  );
}

function People({ owner }: { owner: boolean }) {
  const { t } = useApp();
  const { toast } = useShell();
  const { caseId } = useCase();
  const people = useQuery<Assignment[]>("GET", `/cases/${caseId}/assignments`);
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<Assignment | null>(null);
  const action = useAction();
  return (
    <Panel
      title={t.cases.people}
      actions={owner && <Button small icon={UserPlus} onClick={() => setAdding(true)}>{t.cases.assign}</Button>}
    >
      <Loaded of={people}>
        {(data) => data.length === 0 ? <p className="text-muted">{t.cases.noPeople}</p> : (
          <ul className="divide-y divide-line">
            {data.map((one) => (
              <li key={one.user_id} className="flex items-center justify-between gap-3 py-1.5">
                <span>
                  {one.display_name}{" "}
                  <span className="text-sm text-muted">{t.cases.since(formatMoment(one.assigned_at, t))}</span>
                </span>
                {owner && (
                  <Button small look="quiet" onClick={() => { action.clear(); setRemoving(one); }}>{t.cases.revoke}</Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Loaded>
      {adding && (
        <AssignDialog
          taken={(people.data ?? []).map((one) => one.user_id)} onClose={() => setAdding(false)}
          onDone={() => {
            setAdding(false);
            toast(t.cases.assignedToast);
            people.reload();
          }}
        />
      )}
      {removing && (
        <Confirm
          title={t.cases.revokeTitle(removing.display_name)} text={t.cases.revokeText} submit={t.cases.revoke}
          action={action} danger onClose={() => setRemoving(null)}
          onConfirm={() => void action.run(async () => {
            await post(`/cases/${caseId}/assignments/${removing.user_id}/revoke`);
            setRemoving(null);
            toast(t.cases.revokedToast);
            people.reload();
          })}
        />
      )}
    </Panel>
  );
}

function AssignDialog({ taken, onDone, onClose }: { taken: string[]; onDone: () => void; onClose: () => void }) {
  const { t } = useApp();
  const { session } = useShell();
  const { caseId } = useCase();
  const all = useQuery<Colleague[]>("GET", "/investigators");
  const [chosen, setChosen] = useState("");
  const action = useAction();
  const free = (all.data ?? []).filter((one) => one.id !== session.user_id && !taken.includes(one.id));
  return (
    <Dialog
      title={t.cases.assign} onClose={onClose}
      footer={(
        <>
          <Button onClick={onClose}>{t.common.cancel}</Button>
          <Button
            look="primary" busy={action.busy} disabled={!chosen}
            onClick={() => void action.run(async () => {
              await post(`/cases/${caseId}/assignments`, { user_id: chosen });
              onDone();
            })}
          >
            {t.cases.assign}
          </Button>
        </>
      )}
    >
      <div className="flex flex-col gap-3">
        <ErrorNotice error={all.error ?? action.error} />
        {all.data && free.length === 0 ? <p>{t.cases.nobodyLeft}</p> : (
          <SelectField
            label={t.cases.assignTo} value={chosen} onChange={setChosen}
            options={[["", t.cases.assignChoose], ...free.map((one) => [one.id, `${one.display_name} (${one.username})`] as const)]}
          />
        )}
      </div>
    </Dialog>
  );
}

const PAGE = 8;

function History() {
  const { t } = useApp();
  const { caseId } = useCase();
  const [offset, setOffset] = useState(0);
  // One more than shown tells whether there is another page.
  const entries = useQuery<HistoryEntry[]>(
    "GET", `/cases/${caseId}/history${params({ limit: PAGE + 1, offset })}`, undefined, true);
  return (
    <Panel title={t.cases.history} flush>
      <Loaded of={entries}>
        {(data) => (
          <>
            <ul className="divide-y divide-line px-4 pb-2 text-sm">
              {data.slice(0, PAGE).map((one) => (
                <li key={one.seq} className="py-1.5">
                  <p>
                    {describeCode(t.actions, one.action, t, one.action)}{" "}
                    {one.outcome !== "SUCCESS" && (
                      <Badge tone={one.outcome === "DENIED" ? "warn" : "bad"}>{describeCode(t.outcomes, one.outcome, t, one.outcome)}</Badge>
                    )}
                  </p>
                  <p className="text-muted">{one.actor_name ?? t.audit.system}, {formatMoment(one.occurred_at, t)}</p>
                </li>
              ))}
            </ul>
            <Pager offset={offset} limit={PAGE} shown={Math.min(PAGE, data.length)} hasMore={data.length > PAGE} onMove={setOffset} />
          </>
        )}
      </Loaded>
    </Panel>
  );
}
