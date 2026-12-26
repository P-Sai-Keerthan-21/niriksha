import {
  CircleCheck, CircleDashed, CircleX, Copy, FileCheck, FileQuestion, FolderOpen, FolderSearch, LoaderCircle, ScanText,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useApp, useCase, useShell } from "../app/context";
import { Badge, Button, Empty, ErrorNotice, Facts, Loaded, More, Notice, PageTitle, Panel, type Tone } from "../components/basics";
import { Confirm, Dialog } from "../components/Dialog";
import { SelectField, TextField } from "../components/form";
import { useReadings } from "../lib/readings";
import { useActivity, WorkProgress } from "../components/Progress";
import { Table } from "../components/table";
import { post } from "../lib/api";
import { copyText } from "../lib/clipboard";
import { describeCode } from "../lib/errors";
import { canImport, IMPORTABLE, matchesFile } from "../lib/files";
import { formatBytes, formatCount, formatMoment } from "../lib/format";
import { useAction, useKept, useQuery } from "../lib/hooks";
import { dismissImport, startImports, useImports, type ImportJob } from "../lib/imports";
import type { Case, Evidence, ImportSummary, ScanResult } from "../../shared/types";
import { ImportResult } from "./ImportResult";
import { RecogniseDialog } from "./Recognise";

const STATUS: Record<string, [Tone, LucideIcon]> = {
  REGISTERED: ["info", FileQuestion], CONFIRMED: ["info", FileCheck], PROCESSING: ["info", LoaderCircle],
  PROCESSED: ["ok", CircleCheck], FAILED: ["bad", CircleX], NEEDS_OCR: ["warn", ScanText],
  UNSUPPORTED: ["neutral", CircleDashed],
};
const CATEGORIES = ["CDR", "IPDR", "CAF", "BANK_STATEMENT", "OTHER"] as const;
const FILTERS = {
  all: () => true,
  check: (one: Evidence) => one.processing_status === "REGISTERED",
  ready: (one: Evidence) => canImport(one),
  done: (one: Evidence) => one.processing_status === "PROCESSED",
  problem: (one: Evidence) => ["FAILED", "NEEDS_OCR", "UNSUPPORTED"].includes(one.processing_status),
};
type Filter = keyof typeof FILTERS;

const isScan = (one: Evidence): boolean => one.file_type === "PDF_SCANNED" || one.file_type === "IMAGE";
const canConfirm = (one: Evidence): boolean => ["REGISTERED", "FAILED"].includes(one.processing_status);
const canChangeType = (one: Evidence): boolean => canConfirm(one) || one.processing_status === "CONFIRMED";
const PAGE = 50;

export function FileStatus({ status, category }: { status: string; category?: string | null }) {
  const { t } = useApp();
  if (status === "CONFIRMED" && category !== undefined && !IMPORTABLE.includes(category)) {
    return <Badge tone="neutral" icon={FileCheck}>{t.evidence.confirmedOnly}</Badge>;
  }
  const [tone, icon] = STATUS[status] ?? ["neutral", FileQuestion];
  return <Badge tone={tone} icon={icon}>{describeCode(t.evidence.statuses, status, t, status)}</Badge>;
}

export function EvidenceScreen({ one, reload }: { one: Case; reload: () => void }) {
  const { t } = useApp();
  const { session } = useShell();
  const [folder, setFolder] = useState<string | null>(null);
  const [scan, setScan] = useState<ScanResult | null>(null);
  const [round, setRound] = useState(0);
  const action = useAction();
  const [scanning, setScanning] = useState(false);
  const activity = useActivity(one.id, "SCAN", scanning);
  const scanWith = (work: () => Promise<ScanResult>): void => void action.run(async () => {
    setScan(null);
    setScanning(true);
    try {
      setScan(await work());
    } finally {
      setScanning(false);
    }
    setFolder(null);
    setRound((value) => value + 1);
  });
  const choose = (): void => void action.run(async () => {
    setFolder(await window.app.chooseFolder(t.evidence.chooseTitle));
  });

  return (
    <div className="pb-6">
      <PageTitle
        hint={t.evidence.readOnly}
        actions={one.evidence_folder && (
          <Button icon={FolderSearch} busy={action.busy} onClick={() => scanWith(() => post(`/cases/${one.id}/scan`))}>
            {t.evidence.scan}
          </Button>
        )}
      >
        {t.evidence.title}
      </PageTitle>
      <div className="flex flex-col gap-4">
        {!one.evidence_folder && !scan && (
          <Empty
            title={t.evidence.noFolder} icon={FolderOpen}
            action={one.owner_id === session.user_id
              && <Button look="primary" icon={FolderOpen} busy={action.busy} onClick={choose}>{t.evidence.choose}</Button>}
          >
            <p>{t.evidence.noFolderHint}</p>
            {one.owner_id !== session.user_id && <p className="mt-1">{t.evidence.ownerChooses}</p>}
          </Empty>
        )}
        {one.evidence_folder && (
          <p className="flex items-start gap-2 text-sm text-muted">
            <FolderOpen size={16} aria-hidden className="mt-0.5 shrink-0" />
            <span className="break-all">{one.evidence_folder}</span>
          </p>
        )}
        {scanning && !folder && <Notice tone="info" title={t.evidence.scanning}><WorkProgress activity={activity} /></Notice>}
        {!folder && <ErrorNotice error={action.error} />}
        {scan && <ScanReport scan={scan} />}
        {(one.evidence_folder || scan) && <Inventory key={round} />}
      </div>
      {folder && (
        <Confirm
          title={t.evidence.confirmFolderTitle} submit={t.evidence.useFolder} action={action}
          text={(
            <>
              <p className="mb-2 rounded bg-page px-3 py-2 break-all">{folder}</p>
              <p>{t.evidence.confirmFolderText}</p>
              {scanning && <div className="mt-3"><WorkProgress activity={activity} /></div>}
            </>
          )}
          onClose={() => { if (!action.busy) { action.clear(); setFolder(null); } }}
          onConfirm={() => scanWith(async () => {
            const result = await post<ScanResult>(`/cases/${one.id}/folder`, { path: folder });
            reload();
            return result;
          })}
        />
      )}
    </div>
  );
}

function ScanReport({ scan }: { scan: ScanResult }) {
  const { t } = useApp();
  const list = (title: string, names: string[]) => names.length > 0 && (
    <div className="mt-1.5">
      <p>{title}</p>
      <ul className="list-disc pl-5 text-sm">{names.map((name) => <li key={name} className="break-all">{name}</li>)}</ul>
    </div>
  );
  const problem = scan.changed.length + scan.missing.length + scan.unreadable.length > 0;
  return (
    <Notice tone={problem ? "warn" : "ok"} title={t.evidence.scanDone}>
      <p>{t.evidence.scanNew(scan.new)}, {t.evidence.scanUnchanged(scan.unchanged)}</p>
      {list(t.evidence.scanChanged, scan.changed)}
      {list(t.evidence.scanMissing, scan.missing)}
      {list(t.evidence.scanUnreadable, scan.unreadable.map((file) =>
        `${file.relative_path}: ${describeCode(t.evidence.unreadable, file.reason, t)}`))}
    </Notice>
  );
}

function Inventory() {
  const { t } = useApp();
  const { caseId } = useCase();
  const { toast } = useShell();
  const files = useQuery<Evidence[]>("GET", `/cases/${caseId}/evidence`);
  const runs = useQuery<ImportSummary[]>("GET", `/cases/${caseId}/imports`);
  const jobs = useImports(caseId);
  const readings = useReadings();
  const [filter, setFilter] = useKept<Filter>(`${caseId}-files`, "all");
  const [text, setText] = useKept(`${caseId}-files-text`, "");
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [open, setOpen] = useState<string | null>(null);
  const [result, setResult] = useState<ImportSummary | null>(null);
  const [reading, setReading] = useState<string | null>(null);
  const action = useAction();
  const reloadFiles = files.reload;
  const reloadRuns = runs.reload;
  const reload = (): void => { reloadFiles(); reloadRuns(); };

  // Each finished import, and each scan that was read, changes the list.
  const finished = jobs.filter((job) => job.state === "done" || job.state === "failed").length - readings.length;
  const seen = useRef(finished);
  useEffect(() => {
    if (seen.current === finished) return;
    seen.current = finished;
    reloadFiles();
    reloadRuns();
  }, [finished, reloadFiles, reloadRuns]);

  const confirm = (ids: string[]): void => void action.run(async () => {
    await post(`/cases/${caseId}/evidence/confirm`, { evidence_ids: ids });
    setSelected(new Set());
    toast(t.evidence.confirmedToast(ids.length));
    reload();
  });
  const setCategory = (one: Evidence, category: string): void => void action.run(async () => {
    await post(`/cases/${caseId}/evidence/${one.id}/category`, { category });
    toast(t.evidence.categorySaved);
    reload();
  });
  const runOf = (one: Evidence): ImportSummary | undefined =>
    (runs.data ?? []).filter((run) => run.evidence_id === one.id)
      .sort((a, b) => Date.parse(b.finished_at) - Date.parse(a.finished_at))[0];

  return (
    <Loaded of={files}>
      {(data) => {
        if (data.length === 0) return <Empty title={t.evidence.empty}>{t.evidence.emptyHint}</Empty>;
        const shown = data.filter((one) => FILTERS[filter](one) && matchesFile(one, text));
        const confirmable = shown.filter(canConfirm);
        const ready = data.filter((one) => canImport(one) && !jobs.some((job) =>
          job.evidenceId === one.id && (job.state === "waiting" || job.state === "running")));
        const opened = data.find((one) => one.id === open);
        const read = data.find((one) => one.id === reading);
        return (
          <div className="flex flex-col gap-4">
            <Jobs jobs={jobs} onResult={setResult} />
            <ErrorNotice error={action.error ?? runs.error} />
            <div className="flex flex-wrap items-end justify-between gap-3">
              {/* Another choice empties the selection: nothing is confirmed that is not on the list. */}
              <div className="flex flex-wrap items-end gap-3">
                <TextField
                  className="w-72" type="search" label={t.evidence.search} placeholder={t.evidence.searchHint} value={text}
                  onChange={(value) => { setText(value); setSelected(new Set()); }}
                />
                <SelectField
                  className="w-56" label={t.evidence.filter} value={filter}
                  onChange={(value) => { setFilter(value); setSelected(new Set()); }}
                  options={(Object.keys(FILTERS) as Filter[]).map((key) =>
                    [key, `${t.evidence.filters[key]} (${data.filter(FILTERS[key]).length})`] as const)}
                />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {selected.size > 0 && <span className="text-sm text-muted">{t.evidence.selected(selected.size)}</span>}
                <Button
                  look={selected.size > 0 ? "primary" : "plain"} disabled={selected.size === 0} busy={action.busy}
                  onClick={() => confirm([...selected])}
                >
                  {t.evidence.confirm}
                </Button>
                {ready.length > 0 && (
                  <Button look={selected.size > 0 ? "plain" : "primary"} onClick={() => startImports(caseId, ready)}>
                    {t.evidence.importReady(ready.length)}
                  </Button>
                )}
              </div>
            </div>
            {data.some(canConfirm) && <p className="-mt-2 text-sm text-muted">{t.evidence.confirmHint}</p>}
            {shown.length === 0 ? <Empty title={text.trim() ? t.evidence.noMatch : t.evidence.noneInFilter} /> : (
              <Panel flush>
                {confirmable.length > 0 && (
                  <label className="flex items-center gap-2 px-3 py-2 text-sm">
                    <input
                      type="checkbox" className="size-4" checked={confirmable.every((one) => selected.has(one.id))}
                      onChange={(event) => setSelected(new Set(event.target.checked ? confirmable.map((one) => one.id) : []))}
                    />
                    {t.evidence.selectAll}
                  </label>
                )}
                <Table
                  label={t.evidence.title} rows={shown} rowKey={(one) => one.id} pageSize={PAGE}
                  columns={[
                    {
                      head: t.evidence.selectColumn, quiet: true,
                      cell: (one) => canConfirm(one) && (
                        <input
                          type="checkbox" className="mt-1.5 size-4" aria-label={t.evidence.select(one.original_filename)}
                          checked={selected.has(one.id)}
                          onChange={(event) => {
                            const next = new Set(selected);
                            if (event.target.checked) next.add(one.id);
                            else next.delete(one.id);
                            setSelected(next);
                          }}
                        />
                      ),
                    },
                    {
                      head: t.evidence.name, sort: (one) => one.original_filename,
                      cell: (one) => (
                        <div className="min-w-44">
                          <Button look="link" className="max-w-80 min-w-0 shrink break-words" onClick={() => setOpen(one.id)}>{one.original_filename}</Button>
                          <Origin one={one} />
                          <Reason one={one} run={runOf(one)} />
                        </div>
                      ),
                    },
                    { head: t.evidence.type, sort: (one) => describeCode(t.evidence.types, one.file_type, t, one.file_type), cell: (one) => describeCode(t.evidence.types, one.file_type, t, one.file_type) },
                    {
                      head: t.evidence.category, sort: (one) => one.category ?? "",
                      cell: (one) => canChangeType(one)
                        ? <CategoryPicker one={one} onChange={(category) => setCategory(one, category)} />
                        : <Category one={one} />,
                    },
                    { head: t.evidence.size, right: true, sort: (one) => one.size_bytes, cell: (one) => formatBytes(one.size_bytes) },
                    { head: t.evidence.status, tight: true, sort: (one) => describeCode(t.evidence.statuses, one.processing_status, t, one.processing_status), cell: (one) => <>{readings.some((own) => own.evidenceId === one.id) ? <ReadingStatus one={one} />
                      : <FileStatus status={jobs.some((job) => job.evidenceId === one.id && job.state === "running") ? "PROCESSING" : one.processing_status} category={one.category} />}</> },
                    {
                      head: t.evidence.action, quiet: true, right: true,
                      cell: (one) => {
                        const run = runOf(one);
                        if (canImport(one)) {
                          return <Button small disabled={!ready.includes(one)} onClick={() => startImports(caseId, [one])}>{t.evidence.import}</Button>;
                        }
                        if (one.processing_status === "CONFIRMED") return <span className="inline-block max-w-32 text-left whitespace-normal text-muted">{t.evidence.otherType}</span>;
                        if (one.processing_status === "FAILED") return <Button small className="max-w-32 whitespace-normal" busy={action.busy} onClick={() => confirm([one.id])}>{t.evidence.confirmAgain}</Button>;
                        if (one.processing_status === "NEEDS_OCR") return <Button small icon={ScanText} onClick={() => setReading(one.id)}>{t.ocr.action}</Button>;
                        return run && <Button small onClick={() => setResult(run)}>{t.evidence.result}</Button>;
                      },
                    },
                  ]}
                />
              </Panel>
            )}
            {opened && (
              <FileDialog
                one={opened} runs={(runs.data ?? []).filter((run) => run.evidence_id === opened.id)}
                onRead={() => { setOpen(null); setReading(opened.id); }}
                onResult={(run) => { setOpen(null); setResult(run); }} onClose={() => setOpen(null)}
              />
            )}
            {read && <RecogniseDialog key={read.id} one={read} onClose={() => { setReading(null); reload(); }} onFinished={reload} />}
            {result && <ImportResult run={result} onClose={() => setResult(null)} />}
          </div>
        );
      }}
    </Loaded>
  );
}

function ReadingStatus({ one }: { one: Evidence }) {
  const { t } = useApp();
  const activity = useActivity(one.case_id, "OCR", true, one.id);
  const total = activity?.total;
  return (
    <Badge tone="info" icon={LoaderCircle}>
      {total ? t.ocr.readingPage(Math.min(activity.done + 1, total), total) : t.ocr.reading}
    </Badge>
  );
}

/** The folder, and the first characters of the SHA-256. The window of the file shows all of it. */
function Origin({ one }: { one: Evidence }) {
  const folder = one.relative_path.slice(0, -one.original_filename.length).replace(/[\\/]+$/, "");
  return (
    <p className="flex max-w-96 flex-wrap gap-x-3 text-sm break-words text-muted">
      {folder && <span className="min-w-0">{folder}</span>}
      <span title={one.sha256}>SHA-256 {one.sha256.slice(0, 12)}…</span>
    </p>
  );
}

function Category({ one }: { one: Evidence }) {
  const { t } = useApp();
  return <>{one.category ? describeCode(t.evidence.categories, one.category, t, one.category) : t.common.notStated}</>;
}

function CategoryPicker({ one, onChange }: { one: Evidence; onChange: (category: string) => void }) {
  const { t } = useApp();
  return (
    <select
      aria-label={`${t.evidence.category}: ${one.original_filename}`} value={one.category ?? ""}
      onChange={(event) => onChange(event.target.value)} className="control min-h-8 max-w-60 min-w-36 py-1 text-sm"
    >
      {!one.category && <option value="" disabled>{t.common.notStated}</option>}
      {CATEGORIES.map((key) => <option key={key} value={key}>{t.evidence.categories[key]}</option>)}
    </select>
  );
}

/** Why a file cannot be used, in plain words under its name. */
function Reason({ one, run }: { one: Evidence; run?: ImportSummary | undefined }) {
  const { t } = useApp();
  const text = one.processing_status === "FAILED" && run?.failure_code
    ? describeCode(t.imports.failures, run.failure_code, t)
    : one.status_reason && describeCode(t.evidence.reasons, one.status_reason, t);
  return text ? <p className="max-w-[48ch] text-muted">{text}</p> : null;
}

function Jobs({ jobs, onResult }: { jobs: ImportJob[]; onResult: (run: ImportSummary) => void }) {
  const { t } = useApp();
  const { caseId } = useCase();
  const running = jobs.find((job) => job.state === "running");
  const activity = useActivity(caseId, "IMPORT", running !== undefined, running?.evidenceId);
  const waiting = jobs.filter((job) => job.state === "waiting").length;
  return (
    <>
      {running && (
        <Notice tone="info" title={t.evidence.importing(running.name)}>
          <WorkProgress activity={activity} />
          <div className="text-sm text-muted"><Elapsed since={running.startedAt} /></div>
          {waiting > 0 && <p>{t.evidence.waiting(waiting)}</p>}
          <p className="text-sm">{t.evidence.importingHint}</p>
        </Notice>
      )}
      {jobs.map((job) => {
        const dismiss = <Button small onClick={() => dismissImport(job.evidenceId)}>{t.common.close}</Button>;
        if (job.state === "done" && job.summary) {
          const { summary } = job;
          const failed = summary.status === "FAILED";
          return (
            <Notice
              key={job.evidenceId} tone={failed ? "bad" : summary.rows_rejected > 0 ? "warn" : "ok"} title={job.name}
              action={<span className="flex gap-2"><Button small onClick={() => onResult(summary)}>{t.evidence.result}</Button>{dismiss}</span>}
            >
              {failed ? describeCode(t.imports.failures, summary.failure_code, t) : (
                <p>
                  {t.imports.imported}: {formatCount(summary.rows_imported)}, {t.imports.rejected}: {formatCount(summary.rows_rejected)}
                  , {t.imports.duplicates}: {formatCount(summary.rows_duplicate)}
                </p>
              )}
            </Notice>
          );
        }
        if (job.state === "failed") {
          return <div key={job.evidenceId}><p className="mb-1 font-semibold">{job.name}</p><ErrorNotice error={job.error} /></div>;
        }
        if (job.state === "replace") return <Replace key={job.evidenceId} job={job} />;
        return null;
      })}
    </>
  );
}

function Replace({ job }: { job: ImportJob }) {
  const { t } = useApp();
  const action = useAction();
  return (
    <Confirm
      title={t.evidence.replaceTitle} submit={t.evidence.replace} action={action}
      text={<><p className="mb-2 font-semibold break-all">{job.name}</p><p>{t.evidence.replaceText}</p></>}
      onClose={() => dismissImport(job.evidenceId)}
      onConfirm={() => startImports(job.caseId, [{ id: job.evidenceId, original_filename: job.name }], true)}
    />
  );
}

export function Elapsed({ since }: { since: number }) {
  const { t } = useApp();
  const [now, setNow] = useState(since);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return <p aria-hidden>{t.ask.elapsed(Math.max(0, Math.round((now - since) / 1000)))}</p>;
}

function FileDialog({ one, runs, onRead, onResult, onClose }: {
  one: Evidence; runs: ImportSummary[]; onRead: () => void; onResult: (run: ImportSummary) => void; onClose: () => void;
}) {
  const { t } = useApp();
  const { caseId } = useCase();
  const [unchanged, setUnchanged] = useState<boolean | null>(null);
  const action = useAction();
  return (
    <Dialog
      size="wide" title={one.original_filename} onClose={onClose}
      footer={(
        <>
          {isScan(one) && one.processing_status !== "UNSUPPORTED" && (
            <Button icon={ScanText} onClick={onRead}>{one.processing_status === "NEEDS_OCR" ? t.ocr.action : t.ocr.again}</Button>
          )}
        <Button
          busy={action.busy} icon={FileCheck}
          onClick={() => void action.run(async () => {
            setUnchanged(null);
            const { matches_original } = await post<{ matches_original: boolean }>(`/cases/${caseId}/evidence/${one.id}/verify`);
            setUnchanged(matches_original);
          })}
        >
          {t.evidence.verify}
        </Button>
        </>
      )}
    >
      <div className="flex flex-col gap-4">
        <ErrorNotice error={action.error} />
        {unchanged !== null && (
          <Notice tone={unchanged ? "ok" : "bad"}>{unchanged ? t.evidence.verified : t.evidence.changedFile}</Notice>
        )}
        <Facts
          items={[
            [t.evidence.status, <FileStatus key="s" status={one.processing_status} category={one.category} />],
            [t.evidence.reason, one.status_reason && describeCode(t.evidence.reasons, one.status_reason, t)],
            [t.evidence.type, `${describeCode(t.evidence.types, one.file_type, t, one.file_type)} (${one.file_format})`],
            [t.evidence.category, <Category key="c" one={one} />],
            [t.evidence.size, `${formatBytes(one.size_bytes)} (${formatCount(one.size_bytes)} B)`],
            ["SHA-256", (
              <span key="h" className="flex items-start gap-2">
                <span className="font-mono text-sm break-all">{one.sha256}</span>
                <Button
                  small look="quiet" icon={Copy} aria-label={t.evidence.copyHash} title={t.evidence.copyHash}
                  onClick={() => copyText(one.sha256)}
                />
              </span>
            )],
            [t.evidence.path, <span key="p" className="break-all">{one.relative_path}</span>],
            [t.evidence.modified, one.source_modified_at && formatMoment(one.source_modified_at, t)],
            [t.evidence.added, formatMoment(one.ingested_at, t)],
            [t.evidence.note, one.provenance_note],
          ]}
        />
        {runs.length > 0 && (
          <More label={`${t.imports.title} (${runs.length})`} open>
            <ul className="flex flex-col gap-1">
              {runs.map((run) => (
                <li key={run.id}>
                  <Button look="link" onClick={() => onResult(run)}>
                    {formatMoment(run.finished_at, t)}: {run.status === "FAILED" ? t.imports.failed : t.imports.succeeded}
                  </Button>
                  {run.superseded_by && <span className="ml-2 text-sm text-muted">{t.imports.superseded}</span>}
                </li>
              ))}
            </ul>
          </More>
        )}
      </div>
    </Dialog>
  );
}
