/** Searches with forms. They need no assistant, and every row leads to its original line. */

import { Search as SearchIcon } from "lucide-react";
import { useState } from "react";

import { useApp, useCase } from "../app/context";
import type { CasePage, SearchTab } from "../app/route";
import { Button, Empty, Loaded, More, PageTitle, Panel } from "../components/basics";
import { Limitations } from "../components/evidence";
import { CheckField, Form, SelectField, TextField, TimeField } from "../components/form";
import { PeriodFields } from "../components/PeriodFields";
import { ResultTable } from "../components/ResultTable";
import { Pager, Tabs } from "../components/table";
import { query as params } from "../lib/api";
import { formatMoment } from "../lib/format";
import { useKept, useQuery } from "../lib/hooks";
import {
  checkForm, describeSearch, EMPTY_FORM, fromFilter, toFilter, type FormErrors, type SearchForm,
} from "../lib/search";
import type { Evidence, QueryResult } from "../../shared/types";
import { PaymentSearch } from "./Payments";

type CallTab = Exclude<SearchTab, "PAYMENTS">;
type FormTab = Exclude<CallTab, "IMPORT_QUALITY">;
const TABS: SearchTab[] = [
  "NUMBER_SUMMARY", "CONTACTS", "CALLS", "DAYS", "SHARED_NUMBERS", "PAYMENTS", "IMPORT_QUALITY"];
const ROUTES: Record<FormTab, string> = {
  NUMBER_SUMMARY: "number-summary", CONTACTS: "contacts", CALLS: "calls", DAYS: "days",
  SHARED_NUMBERS: "shared-numbers",
};
const PAGE = 50;

interface Kept {
  tab: SearchTab;
  form: SearchForm;
  /** The form behind the shown results. Null until the first search. */
  ran: SearchForm | null;
  busiest: boolean;
}

export function SearchScreen({ given }: { given: Extract<CasePage, { page: "search" }> }) {
  const { t } = useApp();
  const { caseId, goTo } = useCase();
  const [stored, store] = useKept<Kept>(`${caseId}-search`, {
    tab: "NUMBER_SUMMARY", form: EMPTY_FORM, ran: null, busiest: false,
  });
  // Opened from an answer: that search wins over the one used before.
  const [moved, setMoved] = useState<Kept | null>(given.tab ? {
    tab: given.tab, form: given.form ?? EMPTY_FORM, ran: given.form ?? null, busiest: false,
  } : null);
  const state = moved ?? stored;
  const { tab } = state;
  const change = (values: Partial<Kept>): void => {
    setMoved(null);
    store({ ...state, ...values });
  };
  return (
    <div className="pb-6">
      <PageTitle hint={t.search.intro}>{t.search.title}</PageTitle>
      <Tabs
        label={t.search.title} value={tab} tabs={TABS.map((one) => [one, t.search.tabs[one]] as const)}
        onChange={(next) => change({ tab: next, ran: null })}
      />
      <p className="-mt-1 mb-3 text-muted">{t.search.explain[tab]}</p>
      {tab === "PAYMENTS" ? <PaymentSearch given={given.payments} /> : (
        <div className="flex flex-col gap-4">
          {tab !== "IMPORT_QUALITY" && (
            <CallForm
              key={tab} tab={tab} form={state.form} busiest={state.busiest}
              onBusiest={(busiest) => change({ busiest })} onChange={(form) => change({ form })}
              onSubmit={(form) => change({ form, ran: { ...form } })}
              onClear={() => change({ form: EMPTY_FORM, ran: null })}
            />
          )}
          {tab === "IMPORT_QUALITY" || state.ran ? (
            <Results
              key={JSON.stringify([tab, state.ran, state.busiest])} tab={tab}
              form={state.ran ?? EMPTY_FORM} busiest={state.busiest}
              onShowCalls={(form) => goTo({ page: "search", tab: "CALLS", form })}
            />
          ) : <Empty title={t.search.before}>{t.search.beforeHint}</Empty>}
        </div>
      )}
    </div>
  );
}

function useFiles(): Evidence[] {
  const { caseId } = useCase();
  return useQuery<Evidence[]>("GET", `/cases/${caseId}/evidence`).data ?? [];
}

function CallForm({ tab, form, busiest, onBusiest, onChange, onSubmit, onClear }: {
  tab: FormTab; form: SearchForm; busiest: boolean; onBusiest: (value: boolean) => void;
  onChange: (form: SearchForm) => void; onSubmit: (form: SearchForm) => void; onClear: () => void;
}) {
  const { t } = useApp();
  const files = useFiles().filter((one) => one.processing_status === "PROCESSED" && one.category === "CDR");
  const [tried, setTried] = useState(false);
  const errors = checkForm(tab, form);
  const shown: FormErrors = tried ? errors : {};
  const set = (values: Partial<SearchForm>): void => onChange({ ...form, ...values });
  const message = (name: keyof SearchForm): string | undefined => shown[name] && t.search.errors[shown[name]];
  const byNumber = tab !== "SHARED_NUMBERS";
  const text = (name: "number" | "contact", label: string) => (
    <TextField
      className="w-52" label={label} inputMode="tel" maxLength={50} value={form[name]} error={message(name)}
      onChange={(value) => set({ [name]: value })}
    />
  );
  return (
    <Panel>
      <Form
        label={t.search.tabs[tab]} className="flex flex-col gap-3"
        onSubmit={() => {
          setTried(true);
          if (Object.keys(errors).length === 0) onSubmit(form);
        }}
      >
        <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
          {byNumber && text("number", t.search.number)}
          {byNumber && tab !== "CONTACTS" && text("contact", t.search.contact)}
          <PeriodFields form={form} errors={shown} set={set} />
        </div>
        <p className="text-sm text-muted">{t.search.toHint}</p>
        {byNumber && (
          <More
            label={t.search.moreFilters}
            open={Boolean(form.direction || form.kind || form.dailyFrom || form.dailyTo || form.evidenceId)}
          >
            <div className="flex flex-wrap items-start gap-x-4 gap-y-3 pb-1">
              <SelectField
                className="w-48" label={t.search.direction} value={form.direction} error={message("direction")}
                onChange={(direction) => set({ direction })}
                options={[["", t.search.anyDirection], ...(["INCOMING", "OUTGOING", "SELF"] as const)
                  .map((one) => [one, t.search.directions[one] ?? one] as const)]}
              />
              <SelectField
                className="w-48" label={t.search.kind} value={form.kind} onChange={(kind) => set({ kind })}
                options={[["", t.search.anyKind], ...(["VOICE", "SMS", "UNKNOWN"] as const)
                  .map((one) => [one, t.search.kinds[one] ?? one] as const)]}
              />
              <TimeField className="w-36" label={t.search.dailyFrom} value={form.dailyFrom} error={message("dailyFrom")} onChange={(dailyFrom) => set({ dailyFrom })} />
              <TimeField className="w-36" label={t.search.dailyTo} value={form.dailyTo} error={message("dailyTo")} onChange={(dailyTo) => set({ dailyTo })} />
              <SelectField
                className="w-64" label={t.search.file} value={form.evidenceId} onChange={(evidenceId) => set({ evidenceId })}
                options={[["", t.search.anyFile], ...files.map((one) => [one.id, one.original_filename] as const)]}
              />
            </div>
            <p className="mt-1 text-sm text-muted">{t.search.dailyHint}</p>
          </More>
        )}
        {tab === "DAYS" && <CheckField label={t.search.busiestFirst} checked={busiest} onChange={onBusiest} />}
        <div className="flex gap-2">
          <Button look="primary" type="submit" icon={SearchIcon}>{t.search.submit}</Button>
          <Button onClick={() => { setTried(false); onClear(); }}>{t.search.clear}</Button>
        </div>
      </Form>
    </Panel>
  );
}

function Results({ tab, form, busiest, onShowCalls }: {
  tab: CallTab; form: SearchForm; busiest: boolean; onShowCalls: (form: SearchForm) => void;
}) {
  const { t } = useApp();
  const { caseId } = useCase();
  const files = useFiles();
  const [offset, setOffset] = useState(0);
  const base = `/cases/${caseId}/queries`;
  const paged = tab !== "NUMBER_SUMMARY" && tab !== "IMPORT_QUALITY";
  const page = paged ? params({ limit: PAGE, offset, busiest_first: tab === "DAYS" ? busiest : undefined }) : "";
  const result = useQuery<QueryResult<unknown>>(
    tab === "IMPORT_QUALITY" ? "GET" : "POST",
    tab === "IMPORT_QUALITY" ? `${base}/import-quality` : `${base}/${ROUTES[tab]}${page}`,
    tab === "IMPORT_QUALITY" ? undefined : toFilter(tab, form), true);
  const file = files.find((one) => one.id === form.evidenceId)?.original_filename;
  const at = (moment: string | null): string => (moment ? formatMoment(moment, t) : "");
  return (
    <Loaded of={result}>
      {(data) => {
        const { searched } = data;
        const none = tab === "NUMBER_SUMMARY" ? data.call_count === 0 : data.results.length === 0;
        return (
          <div className="flex flex-col gap-4">
            <div>
              <h2 className="font-semibold">{describeSearch(t, tab, form, file)}</h2>
              <p className="text-sm text-muted">
                {[
                  `${t.search.searched}: ${t.search.basis(searched.files, at(searched.first_call_at), at(searched.last_call_at))}`,
                  paged && t.search.results(data.result_count),
                  data.call_count !== null && data.record_count !== null && t.search.callCount(data.call_count, data.record_count),
                ].filter(Boolean).join(". ")}
              </p>
            </div>
            {none ? <Empty title={t.search.nothing}>{t.search.nothingHint}</Empty> : (
              <Panel flush>
                <ResultTable result={data} onShowCalls={(filter) => onShowCalls(fromFilter(filter))} />
                {paged && (
                  <Pager offset={data.offset} limit={PAGE} shown={data.results.length} total={data.result_count} onMove={setOffset} />
                )}
              </Panel>
            )}
            <Limitations items={data.limitations} />
          </div>
        );
      }}
    </Loaded>
  );
}
