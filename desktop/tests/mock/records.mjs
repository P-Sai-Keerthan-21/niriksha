// Answers that the backend builds without the model, see backend/app/assistant/records.py. SYNTHETIC.
import * as data from "./data.mjs";

const line = (text_en, text_ta, sources) => ({ text_en, text_ta, sources: sources.slice(0, 5), source_count: sources.length, other_cases: [] });
const rupees = (paise) => `Rs ${(paise / 100).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
const TOPICS = [
  [/payment|பரிவர்த்தனை/, "PAYMENTS", "PAYMENTS", "Payments", "பரிவர்த்தனைகள்", () => data.payments.map((one) => {
    const out = one.debit_paise !== null;
    return line(
      `${one.transaction_at.slice(0, 10)}: ${rupees(one.debit_paise ?? one.credit_paise)} ${out ? "paid out" : "paid in"}, account ${one.account_number}, ${one.description}`,
      `${one.transaction_at.slice(0, 10)}: ${rupees(one.debit_paise ?? one.credit_paise)} ${out ? "செலுத்தப்பட்டது" : "பெறப்பட்டது"}, கணக்கு ${one.account_number}, ${one.description}`, [one.source]);
  })],
  [/next|அடுத்த/, "NEXT_STEPS", "NEXT_STEPS", "Suggested next steps", "பரிந்துரைக்கும் அடுத்த படிகள்", () => data.steps.map((one) => line(one.text_en, one.text_ta, one.records))],
  [/summar|சுருக்கம்/, "SUMMARY", "SUMMARY", "Everything imported in this case", "இந்த வழக்கில் இறக்குமதி ஆன அனைத்தும்",
    () => [line("9 files, 2 of them call records in use.", "9 கோப்புகள்; அவற்றில் 2 அழைப்புப் பதிவுகள் பயன்பாட்டில் உள்ளன.", []), ...data.leads.map((one) => line(one.text_en, one.text_ta, one.records))]],
];
const ADVISORY = {
  NEXT_STEPS: ["Suggestions only. The investigator decides.", "இவை பரிந்துரைகள் மட்டுமே. விசாரணையாளரே முடிவு செய்வார்."],
};

export function recordAnswer(caseId, text) {
  const found = TOPICS.find(([words]) => words.test(text));
  if (!found) return null;
  const [, topic, opens, searched_en, searched_ta, read] = found;
  const lines = caseId === data.mainCase.id ? read() : [];
  const [advisory_en, advisory_ta] = ADVISORY[topic] ?? [null, null];
  const code = `NOTHING_${topic}`;
  return {
    outcome: lines.length ? "ANSWERED" : "REFUSED", refusal: lines.length ? null : { code, text: code }, opens,
    records: {
      topic, searched_en, searched_ta, number: null, account: null, side: null, min_paise: topic === "PAYMENTS" ? 5_000_000 : null,
      first_day: null, last_day: null, for_asker: false, lines, total: lines.length, advisory_en, advisory_ta,
    }, timing_ms: { plan: 2, query: 31 },
  };
}
