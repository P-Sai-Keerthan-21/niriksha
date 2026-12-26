import { Lightbulb, SlidersHorizontal } from "lucide-react";
import { useState } from "react";

import { useApp, useCase } from "../app/context";
import { Badge, Button, Empty, Loaded, More, PageTitle, Panel } from "../components/basics";
import { Limitations, Sources } from "../components/evidence";
import { CheckField, Form, TextField, TimeField } from "../components/form";
import { PeriodFields, type PeriodForm } from "../components/PeriodFields";
import { periodText, Ran } from "../components/Ran";
import { readableDates } from "../lib/format";
import { useKept, useQuery } from "../lib/hooks";
import { checkRules, LEAD_TYPES, NUMBER_RULES, PROPOSED_RULES, readRules, type RuleTexts } from "../lib/rules";
import { checkForm, EMPTY_FORM, periodOf } from "../lib/search";
import type { Lead, Leads as LeadsAnswer, LeadType, Rules } from "../../shared/types";

interface LeadForm extends PeriodForm {
  types: LeadType[];
  rules: RuleTexts;
}
const ALL: LeadForm = {
  types: LEAD_TYPES, rules: PROPOSED_RULES, fromDay: "", fromTime: "", toDay: "", toTime: "",
};

export function Leads() {
  const { t } = useApp();
  const { caseId } = useCase();
  const [form, setForm] = useKept(`${caseId}-leads`, ALL);
  const [ran, setRan] = useKept<LeadForm | null>(`${caseId}-leads-ran`, null);
  const [tried, setTried] = useState(false);
  const changed = JSON.stringify(form) !== JSON.stringify(ran);
  /** After a search the leads come first; the form waits behind one button. */
  const [editing, setEditing] = useState(changed);
  const errors = checkForm("SHARED_NUMBERS", { ...EMPTY_FORM, ...form });
  const wrong = checkRules(form.rules);
  const set = (values: Partial<LeadForm>): void => setForm({ ...form, ...values });
  const setRule = (name: keyof RuleTexts) => (value: string): void => set({ rules: { ...form.rules, [name]: value } });
  const result = useQuery<LeadsAnswer>("POST", ran && `/cases/${caseId}/indicators`, ran && {
    ...periodOf({ ...EMPTY_FORM, ...ran }), types: ran.types, rules: readRules(ran.rules),
  });
  return (
    <div className="pb-6">
      <PageTitle hint={t.leads.intro}>{t.leads.title}</PageTitle>
      <div className="flex flex-col gap-4">
        {ran && (
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <Ran
              parts={[ran.types.length < LEAD_TYPES.length && ran.types.map((type) => t.leads.types[type]).join(", "), periodText(ran, t)]}
              changed={changed}
            />
            {!editing && <Button icon={SlidersHorizontal} onClick={() => setEditing(true)}>{t.leads.change}</Button>}
          </div>
        )}
        {(editing || !ran) && <Panel>
          <Form
            label={t.leads.title} className="flex flex-col gap-3"
            onSubmit={() => {
              setTried(true);
              if (Object.keys(errors).length + wrong.size > 0 || form.types.length === 0) return;
              setRan({ ...form });
              setEditing(false);
            }}
          >
            <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
              <PeriodFields form={form} errors={tried ? errors : {}} set={set} />
            </div>
            <fieldset>
              <legend className="text-sm font-semibold">{t.leads.kinds}</legend>
              <div className="flex flex-wrap gap-x-5">
                {LEAD_TYPES.map((type) => (
                  <CheckField
                    key={type} label={t.leads.types[type]} checked={form.types.includes(type)}
                    onChange={(on) => set({ types: LEAD_TYPES.filter((one) => (one === type ? on : form.types.includes(one))) })}
                  />
                ))}
              </div>
              {tried && form.types.length === 0 && <p role="alert" className="text-sm text-bad">{t.leads.chooseKind}</p>}
            </fieldset>
            <More label={t.leads.rules} open={wrong.size > 0}>
              <p className="mb-2 text-sm text-muted">{t.leads.rulesHint}</p>
              <div className="grid items-end gap-x-4 gap-y-3 @xl:grid-cols-2 @3xl:grid-cols-3 @5xl:grid-cols-4">
                {(["night_from", "night_to"] as const).map((name) => (
                  <TimeField
                    key={name} label={t.leads.rule[name]} value={form.rules[name]} onChange={setRule(name)}
                    error={wrong.has(name) ? t.search.errors.time : undefined}
                  />
                ))}
                {NUMBER_RULES.map(([name, min, max]) => (
                  <TextField
                    key={name} inputMode="decimal" maxLength={12} label={t.leads.rule[name]} value={form.rules[name]}
                    onChange={setRule(name)} error={wrong.has(name) ? t.leads.ruleError(min, max) : undefined}
                  />
                ))}
              </div>
              <Button small className="mt-3" onClick={() => set({ rules: PROPOSED_RULES })}>{t.leads.resetRules}</Button>
            </More>
            <div><Button look="primary" type="submit" icon={Lightbulb}>{t.leads.submit}</Button></div>
          </Form>
        </Panel>}
        {!ran ? <Empty title={t.leads.before} icon={Lightbulb}>{t.leads.beforeHint}</Empty> : (
          <Loaded of={result}>
            {(data) => (
              <div className="flex flex-col gap-4">
                {data.leads.length === 0
                  ? <Empty title={t.leads.none}>{t.leads.noneHint}</Empty>
                  : <Panel title={t.cases.leadCount(data.leads.length)} flush><LeadList leads={data.leads} rules={data.rules} /></Panel>}
                <Limitations items={data.limitations} />
              </div>
            )}
          </Loaded>
        )}
      </div>
    </div>
  );
}

/** Without `rules` the proposed limits were used, as in the summary of a case. */
export function LeadList({ leads, rules = readRules(PROPOSED_RULES) }: { leads: Lead[]; rules?: Rules }) {
  const { t, language } = useApp();
  return (
    <ul className="divide-y divide-line border-t border-line">
      {leads.map((lead) => (
        <li key={`${lead.type} ${lead.records[0]?.record_id ?? lead.subject}`} className="flex flex-col gap-1.5 px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <h3 className="font-semibold">{t.leads.types[lead.type]}</h3>
            <Badge tone="warn" icon={Lightbulb}>{t.leads.badge}</Badge>
          </div>
          <p className="max-w-[80ch]">{readableDates(language === "ta" ? lead.text_ta : lead.text_en, t)}</p>
          <Sources lines={lead.records} total={lead.record_count} />
          <div className="grid gap-x-6 gap-y-1.5 text-sm @3xl:grid-cols-2">
            <p className="max-w-[80ch] text-muted"><strong className="block font-semibold">{t.leads.how}</strong> {t.leads.method[lead.type](rules)}</p>
            <p className="max-w-[80ch]"><strong className="block font-semibold">{t.leads.check}</strong> {t.leads.nextCheck[lead.type]}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}
