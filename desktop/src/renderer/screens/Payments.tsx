import { Search } from "lucide-react";
import { useState } from "react";

import { useApp, useCase } from "../app/context";
import { Button, Empty, Loaded, Panel } from "../components/basics";
import { Limitations, Sources } from "../components/evidence";
import { Form, SelectField, TextField } from "../components/form";
import { PeriodFields, type PeriodForm } from "../components/PeriodFields";
import { periodText, Ran } from "../components/Ran";
import { Pager, Table } from "../components/table";
import { paymentMoment } from "../lib/fields";
import { formatMoney } from "../lib/format";
import { useKept, useQuery } from "../lib/hooks";
import { parseRupees } from "../lib/money";
import { checkForm, EMPTY_FORM, periodOf } from "../lib/search";
import type { Payment, Payments } from "../../shared/types";

export interface PaymentForm extends PeriodForm {
  account: string;
  side: "" | "DEBIT" | "CREDIT";
  least: string;
}
export const NOTHING: PaymentForm = {
  account: "", side: "", least: "", fromDay: "", fromTime: "", toDay: "", toTime: "",
};
const PAGE = 50;

function toRequest(form: PaymentForm, offset: number): object {
  const least = parseRupees(form.least);
  return {
    ...periodOf({ ...EMPTY_FORM, ...form }), limit: PAGE, offset,
    ...(form.account.trim() && { account: form.account.trim() }),
    ...(form.side && { side: form.side }), ...(least && { min_paise: least }),
  };
}

export function PaymentSearch({ given }: { given?: PaymentForm | undefined }) {
  const { t } = useApp();
  const { caseId } = useCase();
  const [form, setForm] = useKept(`${caseId}-payments`, NOTHING, given);
  const [ran, setRan] = useKept<PaymentForm | null>(`${caseId}-payments-ran`, null, given);
  const [offset, setOffset] = useState(0);
  const [tried, setTried] = useState(false);
  const errors = checkForm("SHARED_NUMBERS", { ...EMPTY_FORM, ...form });
  const unclear = parseRupees(form.least) === undefined;
  const set = (values: Partial<PaymentForm>): void => setForm({ ...form, ...values });
  const result = useQuery<Payments>(
    "POST", ran && `/cases/${caseId}/transactions`, ran && toRequest(ran, offset), true);
  return (
    <div className="flex flex-col gap-4">
      <Panel>
        <Form
          label={t.search.tabs.PAYMENTS} className="flex flex-col gap-3"
          onSubmit={() => {
            setTried(true);
            if (Object.keys(errors).length > 0 || unclear) return;
            setOffset(0);
            setRan({ ...form });
          }}
        >
          <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
            <TextField className="w-52" label={t.search.account} maxLength={50} value={form.account} onChange={(account) => set({ account })} />
            <SelectField
              className="w-44" label={t.search.side} value={form.side} onChange={(side) => set({ side })}
              options={[["", t.search.anySide], ["DEBIT", t.search.paidOut], ["CREDIT", t.search.paidIn]]}
            />
            <TextField
              className="w-44" label={t.search.minAmount} inputMode="decimal" maxLength={16} value={form.least}
              onChange={(least) => set({ least })} error={tried && unclear ? t.search.amountError : undefined}
            />
            <PeriodFields form={form} errors={tried ? errors : {}} set={set} />
          </div>
          <p className="text-sm text-muted">{t.search.toHint}</p>
          <div className="flex gap-2">
            <Button look="primary" type="submit" icon={Search}>{t.search.submit}</Button>
            <Button onClick={() => { setForm(NOTHING); setRan(null); setTried(false); }}>{t.search.clear}</Button>
          </div>
        </Form>
      </Panel>
      {!ran ? <Empty title={t.search.before}>{t.search.beforeHint}</Empty> : (
        <Loaded of={result}>
          {(data) => (
            <div className="flex flex-col gap-4">
              <Ran
                parts={[
                  ran.account.trim() && t.ran.account(ran.account.trim()),
                  ran.side && (ran.side === "DEBIT" ? t.search.paidOut : t.search.paidIn),
                  ran.least.trim() && t.ran.least(formatMoney(parseRupees(ran.least) ?? 0)), periodText(ran, t),
                ]}
                changed={JSON.stringify(form) !== JSON.stringify(ran)}
              />
              {data.total === 0 ? <Empty title={t.search.noPayments}>{t.search.noPaymentsHint}</Empty> : (
                <>
                  <p>
                    <strong>{t.search.results(data.total)}</strong>.{" "}
                    {t.search.paidTotals(formatMoney(data.debit_paise), formatMoney(data.credit_paise))}
                  </p>
                  <Panel flush>
                    <PaymentTable rows={data.results} />
                    <Pager offset={offset} limit={PAGE} shown={data.results.length} total={data.total} onMove={setOffset} />
                  </Panel>
                </>
              )}
              <Limitations items={data.limitations} />
            </div>
          )}
        </Loaded>
      )}
    </div>
  );
}

export function PaymentTable({ rows }: { rows: Payment[] }) {
  const { t } = useApp();
  const money = (paise: number | null): string => (paise === null ? "" : formatMoney(paise));
  return (
    <Table
      label={t.search.tabs.PAYMENTS} rows={rows} rowKey={(one) => one.source.record_id}
      columns={[
        { head: t.search.paidAt, cell: (one) => (
          <span className="block min-w-28">
            {paymentMoment(one.transaction_at, one.has_time, t)}
            <span className="mt-1 block"><Sources lines={[one.source]} short /></span>
          </span>
        ) },
        {
          head: t.search.account,
          cell: (one) => <>{one.account_number ?? "–"}{one.holder_name && <span className="block text-muted">{one.holder_name}</span>}</>,
        },
        {
          head: t.search.otherParty,
          cell: (one) => (
            <>
              {one.counterparty_name ?? one.counterparty_account ?? "–"}
              {one.description && <span className="block max-w-[44ch] break-words text-muted">{one.description}</span>}
            </>
          ),
        },
        { head: t.search.paidOut, right: true, cell: (one) => money(one.debit_paise) },
        { head: t.search.paidIn, right: true, cell: (one) => money(one.credit_paise) },
        { head: t.search.balance, right: true, cell: (one) => money(one.balance_paise) },
      ]}
    />
  );
}
