import { Banknote, Globe, MessageSquare, Phone as PhoneIcon, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { useApp, useCase } from "../app/context";
import { Button, Empty, Loaded, PageTitle, Panel } from "../components/basics";
import { Limitations, Phone, Sources } from "../components/evidence";
import { CheckField, Form, TextField } from "../components/form";
import { PeriodFields, type PeriodForm } from "../components/PeriodFields";
import { periodText, Ran } from "../components/Ran";
import { Pager } from "../components/table";
import { TimelineChart } from "../components/TimelineChart";
import { formatBytes, formatDay, formatDuration, formatMoney, splitMoment } from "../lib/format";
import { useKept, useQuery } from "../lib/hooks";
import { bucketsOf } from "../lib/buckets";
import { checkForm, EMPTY_FORM, looksLikePhone, periodOf } from "../lib/search";
import type { EventKind, Timeline, TimelineEvent } from "../../shared/types";

const KINDS: EventKind[] = ["CALL", "SMS", "SESSION", "PAYMENT"];
const ICONS: Record<EventKind, LucideIcon> = {
  CALL: PhoneIcon, SMS: MessageSquare, SESSION: Globe, PAYMENT: Banknote,
};
const PAGE = 100;

interface TimelineForm extends PeriodForm {
  number: string;
  kinds: EventKind[];
}
const ALL: TimelineForm = { number: "", kinds: KINDS, fromDay: "", fromTime: "", toDay: "", toTime: "" };

export function TimelineScreen() {
  const { t } = useApp();
  const { caseId } = useCase();
  const [form, setForm] = useKept(`${caseId}-timeline`, ALL);
  const [ran, setRan] = useKept(`${caseId}-timeline-ran`, ALL);
  const [offset, setOffset] = useState(0);
  const [tried, setTried] = useState(false);
  const errors = checkForm("SHARED_NUMBERS", { ...EMPTY_FORM, ...form });
  const badNumber = form.number.trim() !== "" && !looksLikePhone(form.number);
  const set = (values: Partial<TimelineForm>): void => setForm({ ...form, ...values });
  /** Another period for the search that is shown. */
  const show = (period: PeriodForm): void => {
    setOffset(0);
    setForm({ ...form, ...period });
    setRan({ ...ran, ...period });
  };
  const wholePeriod = (ran.fromDay || ran.toDay) && (
    <Button small onClick={() => show({ fromDay: "", fromTime: "", toDay: "", toTime: "" })}>{t.timeline.wholePeriod}</Button>
  );
  const result = useQuery<Timeline>("POST", `/cases/${caseId}/timeline`, {
    ...periodOf({ ...EMPTY_FORM, ...ran }), ...(ran.number.trim() && { number: ran.number.trim() }),
    kinds: ran.kinds, limit: PAGE, offset,
  }, true);
  return (
    <div className="pb-6">
      <PageTitle hint={t.timeline.intro}>{t.timeline.title}</PageTitle>
      <div className="flex flex-col gap-4">
        <Panel>
          <Form
            label={t.timeline.title} className="flex flex-col gap-3"
            onSubmit={() => {
              setTried(true);
              if (Object.keys(errors).length > 0 || badNumber || form.kinds.length === 0) return;
              setOffset(0);
              setRan({ ...form });
            }}
          >
            <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
              <TextField
                className="w-52" label={t.search.number} inputMode="tel" maxLength={50} value={form.number}
                onChange={(number) => set({ number })} error={tried && badNumber ? t.search.errors.phone : undefined}
              />
              <PeriodFields form={form} errors={tried ? errors : {}} set={set} />
            </div>
            <fieldset className="flex flex-wrap items-center gap-x-5">
              <legend className="float-left mr-1 text-sm font-semibold">{t.timeline.show}</legend>
              {KINDS.map((kind) => (
                <CheckField
                  key={kind} label={t.timeline.kinds[kind]} checked={form.kinds.includes(kind)}
                  onChange={(on) => set({ kinds: KINDS.filter((one) => (one === kind ? on : form.kinds.includes(one))) })}
                />
              ))}
            </fieldset>
            {tried && form.kinds.length === 0 && <p role="alert" className="text-sm text-bad">{t.timeline.chooseKind}</p>}
            <div><Button look="primary" type="submit">{t.timeline.apply}</Button></div>
          </Form>
        </Panel>
        <Loaded of={result}>
          {(data) => (
            <div className="flex flex-col gap-4">
              <Ran
                parts={[ran.number.trim(), ran.kinds.length < KINDS.length && ran.kinds.map((kind) => t.timeline.kinds[kind]).join(", "), periodText(ran, t)]}
                changed={JSON.stringify(form) !== JSON.stringify(ran)}
              />
              {data.by_day.length > 0 && (
                <Panel
                  title={t.timeline.chart[bucketsOf(data.by_day).unit]}
                  actions={wholePeriod}
                >
                  <TimelineChart days={data.by_day} onSelect={(fromDay, toDay) => show({ fromDay, fromTime: "", toDay, toTime: "" })} />
                </Panel>
              )}
              {data.events.length === 0 ? <Empty title={t.timeline.empty} action={wholePeriod}>{t.timeline.emptyHint}</Empty> : (
                <Panel flush>
                  <Days events={data.events} />
                  <Pager offset={offset} limit={PAGE} shown={data.events.length} total={data.total} onMove={setOffset} />
                </Panel>
              )}
              <Limitations items={data.limitations} />
            </div>
          )}
        </Loaded>
      </div>
    </div>
  );
}

function Days({ events }: { events: TimelineEvent[] }) {
  const { t } = useApp();
  const days = new Map<string, TimelineEvent[]>();
  for (const event of events) {
    const day = splitMoment(event.at)?.day ?? event.at;
    days.set(day, [...(days.get(day) ?? []), event]);
  }
  return [...days].map(([day, own]) => (
    <section key={day}>
      <h2 className="border-y border-line bg-page px-4 py-1.5 text-sm font-semibold">{formatDay(day, t)}</h2>
      <ol className="divide-y divide-line">
        {own.map((event) => {
          const Icon = ICONS[event.kind];
          return (
            <li key={event.source.record_id} className="grid grid-cols-[5.5rem_minmax(0,1fr)] items-start gap-x-3 gap-y-1 px-4 py-2 @3xl:grid-cols-[6.5rem_10rem_minmax(0,1fr)_auto]">
              <span className={event.has_time ? "font-semibold" : "text-sm text-muted"}>
                {event.has_time ? splitMoment(event.at)?.time : t.common.noTime}
              </span>
              <span className="flex items-center gap-2 text-sm">
                <Icon size={16} aria-hidden className="shrink-0 text-muted" />{t.timeline.kind[event.kind]}
              </span>
              <div className="col-start-2 min-w-0 text-sm @3xl:col-start-3"><Details event={event} /></div>
              <div className="col-start-2 @3xl:col-start-4"><Sources lines={[event.source]} /></div>
            </li>
          );
        })}
      </ol>
    </section>
  ));
}

const words = (value: unknown): string => (typeof value === "string" ? value : "");
const count = (value: unknown): number | null => (typeof value === "number" ? value : null);

function Details({ event }: { event: TimelineEvent }) {
  const { t } = useApp();
  const { details: d } = event;
  if (event.kind === "PAYMENT") {
    const out = count(d.debit_paise);
    const into = count(d.credit_paise);
    return (
      <>
        <p>
          {out !== null && <>{t.search.paidOut} <strong>{formatMoney(out)}</strong> </>}
          {into !== null && <>{t.search.paidIn} <strong>{formatMoney(into)}</strong> </>}
          <span className="text-muted">({t.search.account} {words(d.account_number) || "–"})</span>
        </p>
        <p className="break-words text-muted">
          {[words(d.counterparty_name), words(d.counterparty_account), words(d.description)].filter(Boolean).join(", ")}
        </p>
      </>
    );
  }
  if (event.kind === "SESSION") {
    const sent = count(d.upload_bytes);
    const received = count(d.download_bytes);
    return (
      <>
        <p>{words(d.subscriber) ? <Phone value={words(d.subscriber)} /> : t.common.notStated}</p>
        <p className="text-muted">
          {[
            words(d.public_ip) && `${t.fields.public_ip} ${words(d.public_ip)}${count(d.public_port) === null ? "" : ` : ${count(d.public_port)}`}`,
            words(d.destination_ip) && `${t.fields.destination_ip} ${words(d.destination_ip)}`,
            sent !== null && received !== null && t.timeline.data(formatBytes(sent), formatBytes(received)),
          ].filter(Boolean).join(", ")}
        </p>
      </>
    );
  }
  const duration = count(d.duration_seconds);
  return (
    <>
      <p className="flex flex-wrap items-center gap-x-2">
        <Phone value={words(d.calling_number)} /><span className="text-muted">{t.timeline.to}</span>
        <Phone value={words(d.called_number)} />
        {duration !== null && event.kind === "CALL" && <span>{formatDuration(duration, t)}</span>}
      </p>
      {(words(d.tower_location) || words(d.cell_id)) && (
        <p className="text-muted">
          {[words(d.tower_location), words(d.cell_id) && `${t.fields.cell_id} ${words(d.cell_id)}`].filter(Boolean).join(", ")}
        </p>
      )}
    </>
  );
}
