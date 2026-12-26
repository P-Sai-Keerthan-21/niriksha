import { useState } from "react";

import { useApp, useCase, useShell } from "../app/context";
import { Button, Empty, Facts, Loaded, PageTitle, Panel } from "../components/basics";
import { Limitations, Phone, PhoneText, Sources } from "../components/evidence";
import { Form, TextField } from "../components/form";
import { PeriodFields, type PeriodForm } from "../components/PeriodFields";
import { Table, Tabs } from "../components/table";
import { describeCode } from "../lib/errors";
import { readableFields } from "../lib/fields";
import { formatBytes, formatCount, formatDuration, formatMoment } from "../lib/format";
import { useKept, useQuery } from "../lib/hooks";
import { checkForm, EMPTY_FORM, periodOf } from "../lib/search";
import type { CaseMatch, Profile } from "../../shared/types";
import { PaymentTable } from "./Payments";

interface NumberForm extends PeriodForm {
  number: string;
}
const NOTHING: NumberForm = { number: "", fromDay: "", fromTime: "", toDay: "", toTime: "" };

export function Numbers({ given, links }: { given?: string | undefined; links?: boolean | undefined }) {
  const { t } = useApp();
  const { caseId } = useCase();
  const [tab, setTab] = useState<"profile" | "links">(links ? "links" : "profile");
  const [kept, keep] = useKept<NumberForm>(`${caseId}-number`, NOTHING);
  const start = given ? { ...NOTHING, number: given } : kept;
  const [form, setForm] = useState(start);
  const [ran, setRan] = useState<NumberForm | null>(start.number ? start : null);
  const [tried, setTried] = useState(false);
  const errors = checkForm("NUMBER_SUMMARY", { ...EMPTY_FORM, ...form });
  return (
    <div className="pb-6">
      <PageTitle hint={tab === "profile" ? t.numbers.profileIntro : t.numbers.linksIntro}>{t.numbers.title}</PageTitle>
      <Tabs
        label={t.numbers.title} value={tab} onChange={setTab}
        tabs={[["profile", t.numbers.tabs.profile], ["links", t.numbers.tabs.links]]}
      />
      {tab === "links" ? <Links /> : (
        <div className="flex flex-col gap-4">
          <Panel>
            <Form
              label={t.numbers.tabs.profile} className="flex flex-wrap items-start gap-x-4 gap-y-3"
              onSubmit={() => {
                setTried(true);
                if (Object.keys(errors).length > 0) return;
                keep(form);
                setRan({ ...form });
              }}
            >
              <TextField
                className="w-52" label={t.search.number} inputMode="tel" maxLength={50} value={form.number}
                onChange={(number) => setForm({ ...form, number })}
                error={tried && errors.number ? t.search.errors[errors.number] : undefined}
              />
              <PeriodFields form={form} errors={tried ? errors : {}} set={(values) => setForm({ ...form, ...values })} />
              <Button look="primary" type="submit" className="mt-6">{t.numbers.submit}</Button>
            </Form>
          </Panel>
          {ran ? <ProfileView form={ran} /> : <Empty title={t.numbers.before}>{t.numbers.beforeHint}</Empty>}
        </div>
      )}
    </div>
  );
}

function ProfileView({ form }: { form: NumberForm }) {
  const { t } = useApp();
  const { caseId, goTo } = useCase();
  const { go } = useShell();
  const profile = useQuery<Profile>("POST", `/cases/${caseId}/profile`, {
    number: form.number.trim(), ...periodOf({ ...EMPTY_FORM, ...form }),
  });
  const at = (moment: string | null): string | null => moment && formatMoment(moment, t);
  return (
    <Loaded of={profile}>
      {({ number, calls, subscribers, sessions, payments, payment_count, other_cases, limitations }) => (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-semibold"><PhoneText value={number} /></h2>
            <Button onClick={() => goTo({ page: "search", tab: "CALLS", form: { ...EMPTY_FORM, ...form, number } })}>
              {t.search.showCalls}
            </Button>
          </div>
          <div className="grid items-start gap-4 @4xl:grid-cols-2">
            <Panel title={t.numbers.subscriber}>
              {subscribers.length === 0 ? <p className="text-muted">{t.numbers.noSubscriber}</p> : (
                <div className="flex flex-col gap-4 divide-y divide-line text-sm">
                  {subscribers.map(({ source, ...fields }) => (
                    <div key={source.record_id} className="flex flex-col gap-2 not-last:pb-4">
                      <Facts items={readableFields(fields, t)} />
                      <div><Sources lines={[source]} /></div>
                    </div>
                  ))}
                </div>
              )}
            </Panel>
            <Panel title={t.numbers.calls}>
              {calls.calls === 0 ? <p className="text-muted">{t.numbers.noCalls}</p> : (
                <div className="text-sm">
                  <Facts
                    items={[
                      [t.search.calls, <strong key="n">{formatCount(calls.calls)}</strong>],
                      [t.search.incoming, formatCount(calls.incoming)], [t.search.outgoing, formatCount(calls.outgoing)],
                      [t.search.sms, formatCount(calls.sms)],
                      [t.search.totalDuration, formatDuration(calls.total_duration_seconds, t)],
                      [t.search.first, at(calls.first_at)], [t.search.last, at(calls.last_at)],
                      [t.search.activeDays, formatCount(calls.active_days)],
                      [t.search.contacts, formatCount(calls.unique_contacts)],
                      [t.numbers.repeat, formatCount(calls.repeat_contacts)],
                    ]}
                  />
                  <h3 className="mt-3 mb-1 text-base font-semibold">{t.numbers.top}</h3>
                  <ol className="divide-y divide-line border-y border-line">
                    {calls.top_contacts.map((one) => (
                      <li key={one.contact} className="grid grid-cols-[10rem_minmax(0,1fr)_auto] items-center gap-3 py-1">
                        <Phone value={one.contact} />
                        <svg aria-hidden viewBox="0 0 100 1" preserveAspectRatio="none" className="h-2 w-full">
                          <rect width={(100 * one.calls) / Math.max(...calls.top_contacts.map((all) => all.calls))} height="1" className="fill-kind-call" />
                        </svg>
                        <span className="text-right">{formatCount(one.calls)}</span>
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </Panel>
            <Panel title={t.numbers.sessions}>
              {sessions.sessions === 0 ? <p className="text-muted">{t.numbers.noSessions}</p> : (
                <div className="text-sm">
                  <Facts
                    items={[
                      [t.numbers.sessions, formatCount(sessions.sessions)],
                      [t.search.firstSeen, at(sessions.first_at)], [t.search.lastSeen, at(sessions.last_at)],
                      [t.fields.upload_bytes ?? "", formatBytes(sessions.upload_bytes)],
                      [t.fields.download_bytes ?? "", formatBytes(sessions.download_bytes)],
                      [t.fields.public_ips ?? "", sessions.public_ips.join(", ")],
                    ]}
                  />
                </div>
              )}
            </Panel>
            <Panel title={t.numbers.otherCases}>
              {other_cases.length === 0 ? <p className="text-muted">{t.numbers.noOtherCases}</p> : (
                <ul className="divide-y divide-line">
                  {other_cases.map((one) => (
                    <li key={one.source.record_id} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
                      <Button look="link" onClick={() => go({ screen: "case", caseId: one.case_id, at: { page: "numbers", number } })}>{one.crime_number}</Button>
                      <Sources lines={[one.source]} />
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </div>
          <Panel title={t.numbers.payments} hint={payment_count > payments.length ? t.numbers.paymentsShown(payments.length, payment_count) : undefined} flush>
            {payments.length === 0
              ? <p className="px-4 pb-4 text-muted">{t.numbers.noPayments}</p> : <PaymentTable rows={payments} />}
          </Panel>
          <Limitations items={limitations} />
        </div>
      )}
    </Loaded>
  );
}

function Links() {
  const { t } = useApp();
  const { caseId } = useCase();
  const { go } = useShell();
  const links = useQuery<CaseMatch[]>("GET", `/cases/${caseId}/links`);
  return (
    <Loaded of={links}>
      {(data) => data.length === 0 ? <Empty title={t.numbers.noLinks}>{t.numbers.noLinksHint}</Empty> : (
        <Panel flush>
          <Table
            label={t.numbers.tabs.links} rows={data} rowKey={(one) => `${one.entity_type} ${one.value}`}
            columns={[
              { head: t.numbers.entity, cell: (one) => describeCode(t.numbers.entities, one.entity_type, t, one.entity_type) },
              {
                head: t.numbers.value,
                cell: (one) => (one.entity_type === "PHONE" ? <Phone value={one.value} /> : <strong className={one.entity_type === "NAME" ? "break-words" : "break-all"}>{one.value}</strong>),
              },
              { head: t.numbers.here, cell: (one) => <Sources lines={[one.source]} /> },
              {
                head: t.numbers.otherCase,
                cell: (one) => (
                  <ul className="flex flex-col gap-1.5">
                    {one.other_cases.map((other) => (
                      <li key={other.source.record_id} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <Button look="link" onClick={() => go({ screen: "case", caseId: other.case_id, at: { page: "overview" } })}>{other.crime_number}</Button>
                        <Sources lines={[other.source]} />
                      </li>
                    ))}
                  </ul>
                ),
              },
            ]}
          />
        </Panel>
      )}
    </Loaded>
  );
}
