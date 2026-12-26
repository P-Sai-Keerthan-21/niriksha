import { FileText, FolderOpen, Plus, Scale, Upload } from "lucide-react";
import { useState } from "react";

import { useApp, useCase, useShell } from "../app/context";
import type { DocumentsPage } from "../app/route";
import { Badge, Button, Empty, ErrorNotice, Facts, Loaded, Loading, More, Notice, PageTitle, Panel } from "../components/basics";
import { Confirm, Dialog, useDiscard } from "../components/Dialog";
import { Sources } from "../components/evidence";
import { Form, SelectField, TextArea, TextField } from "../components/form";
import { useActivity, WorkProgress } from "../components/Progress";
import { Table, Tabs } from "../components/table";
import { ApiError, post } from "../lib/api";
import { formatBytes, formatMoment, readableDates } from "../lib/format";
import { useAction, useQuery } from "../lib/hooks";
import type { CaseDocument, DocumentKind, DocumentPreview, DocumentTemplate, LegalAnswer } from "../../shared/types";

export function Documents({ given }: { given: DocumentsPage }) {
  const { t } = useApp();
  const [tab, setTab] = useState<"documents" | "legal">(given.legal ? "legal" : "documents");
  return (
    <div className="pb-6">
      <PageTitle hint={tab === "documents" ? t.documents.intro : undefined}>{t.documents.title}</PageTitle>
      <Tabs
        label={t.documents.title} value={tab} onChange={setTab}
        tabs={[["documents", t.documents.tabs.documents], ["legal", t.documents.tabs.legal]]}
      />
      {tab === "documents" ? <DocumentList given={given} /> : <Legal asked={given.legal ?? false} />}
    </div>
  );
}

function DocumentStatus({ status }: { status: CaseDocument["status"] }) {
  const { t } = useApp();
  return status === "REVIEWED"
    ? <Badge tone="ok">{t.documents.reviewed}</Badge> : <Badge tone="warn">{t.documents.draft}</Badge>;
}

function DocumentList({ given }: { given: DocumentsPage }) {
  const { t } = useApp();
  const { caseId } = useCase();
  const { toast } = useShell();
  const documents = useQuery<CaseDocument[]>("GET", `/cases/${caseId}/documents`);
  const [creating, setCreating] = useState<Omit<DocumentsPage, "page"> | null>(given.template === undefined ? null : given);
  const [adding, setAdding] = useState(false);
  const [reading, setReading] = useState<CaseDocument | null>(null);
  const folder = useAction();
  const create = <Button look="primary" icon={Plus} onClick={() => setCreating({ template: "" })}>{t.documents.create}</Button>;
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-2">
        {create}
        <Button icon={Upload} onClick={() => setAdding(true)}>{t.documents.addTemplate}</Button>
        <Button
          icon={FolderOpen} busy={folder.busy}
          onClick={() => void folder.run(async () => {
            await post(`/cases/${caseId}/documents/open-folder`);
            toast(t.documents.folderOpened);
          })}
        >
          {t.documents.openFolder}
        </Button>
      </div>
      <div className="flex flex-col gap-3">
        <ErrorNotice error={folder.error} />
        <Loaded of={documents}>
          {(data) => data.length === 0 ? <Empty title={t.documents.empty} icon={FileText}>{t.documents.emptyHint}</Empty> : (
            <Panel flush>
              <Table
                label={t.documents.title} rows={data} rowKey={(one) => one.id}
                columns={[
                  { head: t.documents.name, cell: (one) => <Button look="link" className="font-semibold" onClick={() => setReading(one)}>{one.name}</Button> },
                  { head: t.documents.version, right: true, cell: (one) => one.version },
                  { head: t.documents.language, cell: (one) => (one.language === "ta" ? t.ask.tamil : t.ask.english) },
                  { head: t.documents.status, tight: true, cell: (one) => <DocumentStatus status={one.status} /> },
                  {
                    head: t.documents.created,
                    cell: (one) => <>{formatMoment(one.created_at, t)}<span className="block text-muted">{one.created_by_name}</span></>,
                  },
                  { head: t.documents.files, tight: true, cell: (one) => one.files.map((file) => file.file_format.toUpperCase()).join(", ") },
                  {
                    head: t.documents.newVersion, quiet: true, right: true,
                    cell: (one) => <Button small onClick={() => setCreating({ template: one.template, language: one.language, fields: one.fields })}>{t.documents.newVersion}</Button>,
                  },
                ]}
              />
            </Panel>
          )}
        </Loaded>
      </div>
      {creating !== null && (
        <CreateDialog
          given={creating} onClose={() => setCreating(null)}
          onDone={(one) => {
            setCreating(null);
            toast(t.documents.madeToast);
            documents.reload();
            setReading(one);
          }}
        />
      )}
      {adding && <TemplateDialog onClose={() => setAdding(false)} onDone={() => { setAdding(false); toast(t.documents.templateAdded); }} />}
      {reading && <ReadDialog one={reading} onClose={() => setReading(null)} onReviewed={(one) => { setReading(one); documents.reload(); }} />}
    </>
  );
}

function CreateDialog({ given, onDone, onClose }: {
  given: Omit<DocumentsPage, "page">; onDone: (one: CaseDocument) => void; onClose: () => void;
}) {
  const { t, language } = useApp();
  const { caseId } = useCase();
  const templates = useQuery<DocumentTemplate[]>("GET", `/cases/${caseId}/document-templates`);
  const [chosen, setChosen] = useState(given.template ?? "");
  const [written, setWritten] = useState<"en" | "ta">(given.language ?? language);
  const [fields, setFields] = useState<Record<string, string>>(given.fields ?? {});
  const [missing, setMissing] = useState<readonly string[]>([]);
  const action = useAction();
  const activity = useActivity(caseId, "DOCUMENT", action.busy);
  const [typed, setTyped] = useState(false);
  const [close, question] = useDiscard(typed, onClose);
  const template = templates.data?.find((one) => one.key === chosen);
  /** What the officer typed, otherwise what the program found in the case. */
  const valueOf = (field: DocumentTemplate["fields"][number]): string => fields[field.key] ?? field.suggestion ?? "";
  const nameOf = (one: DocumentTemplate): string => (language === "ta" ? one.name_ta : one.name_en);
  const submit = (): void => {
    if (!template) return;
    const empty = template.fields.filter((field) => !valueOf(field).trim()).map((field) => field.key);
    setMissing(empty);
    if (empty.length > 0) return;
    void action.run(async () => {
      try {
        onDone(await post<CaseDocument>(`/cases/${caseId}/documents`, {
          template: template.key, language: written,
          fields: Object.fromEntries(template.fields.map((field) => [field.key, valueOf(field)])),
        }));
      } catch (error) {
        // The engine names what it could not use, such as text with invisible characters.
        if (error instanceof ApiError && error.code === "missing_fields") setMissing(error.detail.split(/,\s*/));
        throw error;
      }
    });
  };
  return (
    <Dialog
      size="wide" title={t.documents.create} onClose={close}
      footer={(
        <>
          <Button onClick={close}>{t.common.cancel}</Button>
          <Button look="primary" busy={action.busy} disabled={!template} onClick={submit}>{t.documents.make}</Button>
        </>
      )}
    >
      {question}
      {templates.error !== undefined && <ErrorNotice error={templates.error} onRetry={templates.reload} />}
      {!templates.data && templates.loading && <Loading />}
      {templates.data && (
        <Form onSubmit={submit} className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
            <SelectField
              label={t.documents.template} value={chosen} onChange={(key) => { setChosen(key); setMissing([]); }}
              options={[["", t.documents.chooseTemplate], ...templates.data.map((one) =>
                [one.key, one.supplied ? `${nameOf(one)} (${t.documents.supplied})` : nameOf(one)] as const)]}
            />
            <SelectField
              label={t.documents.documentLanguage} value={written} onChange={setWritten}
              options={[["en", t.ask.english], ["ta", t.ask.tamil]]}
            />
          </div>
          {template && <Notice tone="info">{template.fields.length > 0 ? t.documents.automatic : t.documents.nothingToFill}</Notice>}
          {action.busy && <WorkProgress activity={activity} />}
          {action.error !== undefined && <ErrorNotice error={action.error} />}
          {missing.length > 0 && action.error === undefined && <Notice tone="bad">{t.documents.missing}</Notice>}
          {template?.fields.map((field) => {
            const own = {
              label: language === "ta" ? field.label_ta : field.label_en, value: valueOf(field),
              hint: field.suggestion && valueOf(field) === field.suggestion ? t.documents.suggested : undefined,
              maxLength: 5000, error: missing.includes(field.key) ? t.common.required : undefined,
              onChange: (value: string) => { setTyped(true); setFields({ ...fields, [field.key]: value }); },
            };
            return field.multiline ? <TextArea key={field.key} rows={3} {...own} /> : <TextField key={field.key} {...own} />;
          })}
        </Form>
      )}
    </Dialog>
  );
}

const KINDS: DocumentKind[] = ["LETTER", "REPORT", "EMAIL"];

function TemplateDialog({ onDone, onClose }: { onDone: () => void; onClose: () => void }) {
  const { t } = useApp();
  const [name, setName] = useState("");
  const [kind, setKind] = useState<DocumentKind>("LETTER");
  const [path, setPath] = useState<string | null>(null);
  const [checked, setChecked] = useState(false);
  const action = useAction();
  const submit = (): void => {
    setChecked(true);
    if (!name.trim() || !path) return;
    void action.run(async () => {
      await post("/document-templates", { name: name.trim(), kind, path });
      onDone();
    });
  };
  return (
    <Dialog
      title={t.documents.addTemplate} onClose={onClose}
      footer={(
        <>
          <Button onClick={onClose}>{t.common.cancel}</Button>
          <Button look="primary" busy={action.busy} onClick={submit}>{t.documents.storeTemplate}</Button>
        </>
      )}
    >
      <Form onSubmit={submit} className="flex flex-col gap-4">
        <p className="text-muted">{t.documents.addTemplateHint}</p>
        <p className="rounded bg-page px-3 py-2 text-sm">{"{{crime_number}} {{station}} {{officer}} {{today}} {{recipient}}"}</p>
        <ErrorNotice error={action.error} />
        <TextField label={t.documents.templateName} value={name} onChange={setName} maxLength={100} autoFocus error={checked && !name.trim() ? t.common.required : undefined} />
        <SelectField
          label={t.documents.templateKind} hint={t.documents.templateKindHint} value={kind} onChange={setKind}
          options={KINDS.map((one) => [one, t.documents.kinds[one]] as const)}
        />
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <Button icon={Upload} onClick={() => void window.app.chooseTemplate(t.documents.chooseFile).then((file) => { if (file) setPath(file); })}>
              {t.documents.chooseFile}
            </Button>
            {path && <span className="text-sm break-all">{path}</span>}
          </div>
          {checked && !path && <p role="alert" className="mt-1 text-sm text-bad">{t.documents.chooseFileFirst}</p>}
        </div>
      </Form>
    </Dialog>
  );
}

function ReadDialog({ one, onReviewed, onClose }: {
  one: CaseDocument; onReviewed: (one: CaseDocument) => void; onClose: () => void;
}) {
  const { t } = useApp();
  const { caseId } = useCase();
  const { toast } = useShell();
  const [asking, setAsking] = useState(false);
  const action = useAction();
  const preview = useQuery<DocumentPreview>("GET", `/cases/${caseId}/documents/${one.id}/preview`);
  return (
    <Dialog
      size="wide" title={`${one.name}, ${t.documents.version} ${one.version}`} onClose={onClose}
      footer={one.status === "DRAFT" && preview.data && (
        <Button look="primary" onClick={() => { action.clear(); setAsking(true); }}>{t.documents.review}</Button>
      )}
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <DocumentStatus status={one.status} />
          {one.reviewed_at && (
            <span className="text-sm text-muted">{one.reviewed_by_name}, {formatMoment(one.reviewed_at, t)}</span>
          )}
        </div>
        <Loaded of={preview}>
          {(data) => (
            <>
              {Object.values(data.intact).includes(false) && <Notice tone="bad">{t.documents.changedFile}</Notice>}
              {data.text && (
                <article lang={one.language} className="rounded-md border border-line bg-page px-6 py-5 whitespace-pre-wrap break-words">
                  {data.text}
                </article>
              )}
              <More label={t.documents.files}>
                <ul className="flex flex-col gap-3 text-sm">
                  {one.files.map((file) => (
                    <li key={file.file_format}>
                      <Facts
                        items={[
                          [t.documents.file, <span key="f" className="break-all">{file.filename} ({formatBytes(file.size_bytes)})</span>],
                          [t.source.sha, <span key="h" className="font-mono break-all">{file.sha256}</span>],
                          [t.evidence.status, data.intact[file.file_format]
                            ? <Badge key="i" tone="ok">{t.documents.intact}</Badge> : <Badge key="i" tone="bad">{t.documents.notIntact}</Badge>],
                        ]}
                      />
                    </li>
                  ))}
                </ul>
              </More>
            </>
          )}
        </Loaded>
      </div>
      {asking && (
        <Confirm
          title={t.documents.reviewTitle} text={t.documents.reviewText} submit={t.documents.review} action={action}
          onClose={() => setAsking(false)}
          onConfirm={() => void action.run(async () => {
            const reviewed = await post<CaseDocument>(`/cases/${caseId}/documents/${one.id}/review`);
            setAsking(false);
            toast(t.documents.reviewedToast);
            onReviewed(reviewed);
          })}
        />
      )}
    </Dialog>
  );
}

/** Asked for only after the officer pressed a button, here or under an answer (FR-10.1). */
function Legal({ asked }: { asked: boolean }) {
  const { t, language } = useApp();
  const { caseId } = useCase();
  const [wanted, setWanted] = useState(asked);
  const answer = useQuery<LegalAnswer>("GET", wanted ? `/cases/${caseId}/legal` : null);
  if (!wanted) {
    return (
      <Empty
        title={t.documents.legalBefore} icon={Scale}
        action={<Button look="primary" onClick={() => setWanted(true)}>{t.documents.legalSubmit}</Button>}
      >
        {t.documents.legalBeforeHint}
      </Empty>
    );
  }
  return (
    <Loaded of={answer}>
      {(data) => (
        <div className="flex flex-col gap-4">
          <Notice tone="warn" title={t.documents.legalAdvisory}>
            {language === "ta" ? data.advisory_ta : data.advisory_en}
          </Notice>
          {data.suggestions.length === 0 ? <Empty title={t.documents.legalNone}>{t.documents.legalNoneHint}</Empty>
            : data.suggestions.map((one) => (
              <Panel
                key={`${one.act} ${one.section}`} title={`${one.act}, ${t.documents.section} ${one.section}`}
                actions={one.reviewed
                  ? <Badge tone="ok">{t.documents.legalReviewed}</Badge>
                  : <Badge tone="warn">{t.documents.legalNotReviewed}</Badge>}
              >
                <p lang="en" className="font-semibold">{one.heading}</p>
                <p lang="en" className="max-w-[80ch]">{one.summary}</p>
                <h3 className="mt-3 mb-1 text-sm font-semibold">{t.documents.legalFacts}</h3>
                <ul className="divide-y divide-line border-t border-line">
                  {one.facts.map((fact, index) => (
                    <li key={index} className="flex flex-col gap-1 py-2">
                      <span className="max-w-[80ch]">{readableDates(language === "ta" ? fact.text_ta : fact.text_en, t)}</span>
                      {fact.records.length > 0 && <Sources lines={fact.records} />}
                    </li>
                  ))}
                </ul>
              </Panel>
            ))}
        </div>
      )}
    </Loaded>
  );
}
