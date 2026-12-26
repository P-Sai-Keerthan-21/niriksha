import { FolderPlus } from "lucide-react";
import { useState } from "react";

import { useApp, useShell } from "../app/context";
import { Button, Empty, ErrorNotice, Loaded, PageTitle, Panel } from "../components/basics";
import { CaseStatus, SyntheticMark } from "../components/CaseStatus";
import { Dialog } from "../components/Dialog";
import { Form, SelectField, TextArea, TextField } from "../components/form";
import { Table } from "../components/table";
import { patch, post } from "../lib/api";
import { formatDay, formatMoment } from "../lib/format";
import { useAction, useKept, useQuery } from "../lib/hooks";
import type { Case, CaseChange, NewCase } from "../../shared/types";

export function Cases() {
  const { t } = useApp();
  const { go, session, toast } = useShell();
  const cases = useQuery<Case[]>("GET", "/cases");
  const [text, setText] = useKept("cases-text", "");
  const [status, setStatus] = useKept("cases-status", "");
  const [creating, setCreating] = useState(false);
  const wanted = text.trim().toLowerCase();
  const matches = (one: Case): boolean => (!status || one.status === status) && (!wanted ||
    [one.crime_number, one.station, one.district, one.description]
      .some((part) => part.toLowerCase().includes(wanted)));
  const create = <Button look="primary" icon={FolderPlus} onClick={() => setCreating(true)}>{t.cases.create}</Button>;
  return (
    <div className="pb-6">
      <PageTitle actions={create}>{t.cases.title}</PageTitle>
      <Loaded of={cases}>
        {(data) => data.length === 0 ? (
          <Empty title={t.dashboard.noCases} action={create}>{t.dashboard.noCasesHint}</Empty>
        ) : (
          <>
            <div className="mb-3 flex flex-wrap gap-3">
              <TextField
                className="w-full max-w-md" type="search" label={t.cases.searchLabel} placeholder={t.cases.searchHint}
                value={text} onChange={setText}
              />
              <SelectField
                className="w-40" label={t.cases.status} value={status} onChange={setStatus}
                options={[["", t.cases.allStatuses], ["OPEN", t.cases.statuses.OPEN ?? ""], ["CLOSED", t.cases.statuses.CLOSED ?? ""]]}
              />
            </div>
            {data.filter(matches).length === 0 ? <Empty title={t.cases.noMatch}>{t.cases.noMatchHint}</Empty> : (
              <Panel flush>
                <Table
                  label={t.cases.title} rows={data.filter(matches)} rowKey={(one) => one.id} pageSize={50}
                  columns={[
                    {
                      head: t.cases.crimeNumber, tight: true, sort: (one) => one.crime_number,
                      cell: (one) => (
                        <Button look="link" className="font-semibold" onClick={() => go({ screen: "case", caseId: one.id, at: { page: "overview" } })}>
                          {one.crime_number}
                        </Button>
                      ),
                    },
                    { head: t.cases.status, tight: true, sort: (one) => one.status, cell: (one) => <span className="flex flex-col items-start gap-1"><CaseStatus status={one.status} /><SyntheticMark crimeNumber={one.crime_number} /></span> },
                    { head: t.cases.station, sort: (one) => one.station, cell: (one) => <>{one.station}<br /><span className="text-muted">{one.district}</span></> },
                    { head: t.cases.description, cell: (one) => <span className="line-clamp-2 max-w-[60ch]">{one.description || "–"}</span> },
                    { head: t.cases.incidentDate, tight: true, sort: (one) => one.incident_date ?? "", cell: (one) => formatDay(one.incident_date, t) },
                    { head: t.cases.lastActivity, tight: true, sort: (one) => Date.parse(one.last_activity_at), cell: (one) => formatMoment(one.last_activity_at, t) },
                    { head: t.cases.people, cell: (one) => (one.owner_id === session.user_id ? t.cases.yours : t.cases.assignedToYou) },
                  ]}
                />
              </Panel>
            )}
          </>
        )}
      </Loaded>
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

const EMPTY: NewCase = { crime_number: "", incident_date: "", station: "", district: "", description: "" };

/** Creates a case, or corrects ``existing``. Only changed details are sent. */
export function CaseDialog({ existing, onDone, onClose }: {
  existing?: Case; onDone: (one: Case) => void; onClose: () => void;
}) {
  const { t } = useApp();
  const [form, setForm] = useState<NewCase>(existing ?? EMPTY);
  const [checked, setChecked] = useState(false);
  const action = useAction();
  const set = (name: keyof NewCase) => (value: string): void => setForm({ ...form, [name]: value });
  const required = (name: keyof NewCase): string | undefined =>
    checked && !form[name].trim() ? t.common.required : undefined;
  const submit = (): void => {
    setChecked(true);
    const clean: NewCase = {
      crime_number: form.crime_number.trim(), incident_date: form.incident_date, station: form.station.trim(),
      district: form.district.trim(), description: form.description.trim(),
    };
    if (!clean.crime_number || !clean.incident_date || !clean.station || !clean.district) return;
    void action.run(async () => {
      if (!existing) return onDone(await post<Case>("/cases", clean));
      const change: CaseChange = {};
      for (const name of ["incident_date", "station", "district", "description"] as const) {
        if (clean[name] !== existing[name]) change[name] = clean[name];
      }
      return onDone(Object.keys(change).length === 0
        ? existing : await patch<Case>(`/cases/${existing.id}`, change));
    });
  };
  return (
    <Dialog
      title={existing ? t.cases.editTitle : t.cases.create} onClose={onClose}
      footer={(
        <>
          <Button onClick={onClose}>{t.common.cancel}</Button>
          <Button look="primary" busy={action.busy} onClick={submit}>{existing ? t.common.save : t.cases.createSubmit}</Button>
        </>
      )}
    >
      <Form onSubmit={submit} className="flex flex-col gap-4">
        <ErrorNotice error={action.error} />
        {existing ? <p className="font-semibold">{existing.crime_number}</p> : (
          <TextField
            label={t.cases.crimeNumber} hint={t.cases.crimeNumberFixed} value={form.crime_number} autoFocus
            onChange={set("crime_number")} maxLength={100} error={required("crime_number")}
          />
        )}
        <TextField label={t.cases.incidentDate} type="date" className="max-w-52" value={form.incident_date} onChange={set("incident_date")} error={required("incident_date")} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t.cases.station} value={form.station} onChange={set("station")} maxLength={200} error={required("station")} />
          <TextField label={t.cases.district} value={form.district} onChange={set("district")} maxLength={200} error={required("district")} />
        </div>
        <TextArea label={t.cases.description} hint={t.cases.descriptionHint} value={form.description} onChange={set("description")} maxLength={10000} />
        <button type="submit" hidden aria-hidden tabIndex={-1} />
      </Form>
    </Dialog>
  );
}
