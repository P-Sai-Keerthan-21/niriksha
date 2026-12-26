// Speaks the protocol of backend/app/server.py with SYNTHETIC data. Tests and screen pictures only:
// a build that can be packaged has no switch to start it.
//
// TN_MOCK_EXIT=4   ends with this code instead of starting
// TN_MOCK_MODEL    state of the model, READY by default
// TN_MOCK_DELAY    milliseconds before an answer of the assistant
// TN_MOCK_IMPORT   milliseconds for an import
import { randomBytes } from "node:crypto";
import http from "node:http";

import * as data from "./mock/data.mjs";
import { ocrRoute } from "./mock/ocr.mjs";
import { recordAnswer } from "./mock/records.mjs";

if (process.env.TN_MOCK_EXIT) process.exit(Number(process.env.TN_MOCK_EXIT));

const token = randomBytes(32).toString("base64url");
const modelState = process.env.TN_MOCK_MODEL ?? "READY";
const wait = (name) => new Promise((done) => setTimeout(done, Number(process.env[name] ?? 0)));
const sessions = new Map();
const passwords = new Map(data.users.map((one) => [one.id, data.PASSWORD]));
const mustChange = new Set(data.users.filter((one) => one.mustChange).map((one) => one.id));
let idleMinutes = 15;
let ocrLimit = 95;
/** What runs right now, as in backend/app/progress.py. */
const activities = new Set();
function begin(user, caseId, work, step, target, total = null) {
  const one = { user: user.id, caseId, view: { id: data.id(5), work, step, target_id: target, done: 0, total, seconds: 0 } };
  activities.add(one);
  return one;
}
/** Shows the steps one after the other during the time that the test asked for. */
async function through(one, steps, name) {
  for (const step of steps) {
    if (one.cancelled) break;
    Object.assign(one.view, step);
    await new Promise((done) => setTimeout(done, Number(process.env[name] ?? 0) / steps.length));
  }
  activities.delete(one);
  if (one.cancelled) throw new Refusal(409, "ai_cancelled", "the question was stopped");
}

class Refusal extends Error {
  constructor(status, code, detail = "") {
    super(code);
    Object.assign(this, { status, code, detail });
  }
}
const denied = () => new Refusal(403, "not_permitted", "you do not have access to this");
const conflict = (detail, code = "conflict") => new Refusal(409, code, detail);

// ----- audit -------------------------------------------------------------------

const audit = [];
function record(user, action, caseId = null, outcome = "SUCCESS", at = new Date()) {
  audit.push({
    seq: audit.length + 1, occurred_at: at.toISOString(), actor_name: user?.display_name ?? null, computer_name: "TEST-PC", action, outcome,
    case_id: caseId, target_type: caseId ? "case" : null, target_id: caseId, metadata: {},
  });
}
[
  ["CASE_CREATED", 0], ["EVIDENCE_FOLDER_SET", 0], ["EVIDENCE_CONFIRMED", 0], ["EVIDENCE_IMPORTED", 0], ["CASE_ASSIGNED", 1], ["CASE_OPENED", 1],
  ["PROFILE_VIEWED", 0], ["EVIDENCE_IMPORTED", 0], ["LEADS_VIEWED", 0], ["CASE_OPENED", 0, "DENIED"], ["ASSISTANT_ASKED", 0], ["ASSISTANT_ANSWERED", 0],
].forEach(([action, index, outcome], n) =>
  record(data.users[index], action, data.cases[index].id, outcome, new Date(Date.UTC(2026, 11, 20, 4 + n, 12))));
const history = (caseId) => audit.filter((one) => one.case_id === caseId).toReversed()
  .map(({ seq, occurred_at, actor_name, action, outcome, target_type }) => ({ seq, occurred_at, actor_name, action, outcome, target_type }));

// ----- searches --------------------------------------------------------------------

const { calls } = data;
const SOURCE = Object.values(data.currentFiles);
const normal = (number) => {
  const digits = String(number).replace(/\D/g, "");
  return digits.length === 10 ? `+91${digits}` : digits.length === 12 ? `+${digits}` : String(number);
};
const kindOf = (call) => (call.type?.startsWith("SMS") ? "SMS" : "VOICE");
const moment = (text) => Date.parse(text);

function search(filter = {}) {
  const number = filter.number && normal(filter.number);
  const contact = filter.contact && normal(filter.contact);
  return calls.filter((call) => {
    const at = moment(call.started_at);
    if (filter.start && at < moment(filter.start)) return false;
    if (filter.end && at >= moment(filter.end)) return false;
    if (number && ![call.calling_number, call.called_number].includes(number)) return false;
    if (contact && ![call.calling_number, call.called_number].includes(contact)) return false;
    if (filter.direction && direction(call, number) !== filter.direction) return false;
    if (filter.kind && kindOf(call) !== filter.kind) return false;
    if (filter.evidence_id && !call.records.some((one) => one.evidence_id === filter.evidence_id)) return false;
    if (filter.daily_from) {
      const clock = call.started_at.slice(11, 16);
      const from = filter.daily_from.slice(0, 5);
      const to = filter.daily_to.slice(0, 5);
      if (from < to ? !(clock >= from && clock < to) : !(clock >= from || clock < to)) return false;
    }
    return true;
  });
}
const direction = (call, number) => (!number ? null : call.calling_number === number ? "OUTGOING" : "INCOMING");
const shape = (call, number) => ({
  calling_number: call.calling_number, called_number: call.called_number, started_at: call.started_at, duration_seconds: call.duration_seconds,
  kind: kindOf(call), direction: direction(call, number), record_count: call.records.length, records: call.records,
});
const seconds = (list) => list.reduce((sum, one) => sum + (one.duration_seconds ?? 0), 0);
const lines = (list) => list.reduce((sum, one) => sum + one.records.length, 0);
const tally = (list, number) => ({
  incoming: list.filter((one) => direction(one, number) === "INCOMING").length,
  outgoing: list.filter((one) => direction(one, number) === "OUTGOING").length,
});
const note = (code, count = null) => ({ code, text: code, count, evidence_ids: [] });
const cleaned = (filter) => ({
  start: null, end: null, number: null, contact: null, direction: null, kind: null, daily_from: null, daily_to: null, evidence_id: null,
  ...filter, ...(filter.number && { number: normal(filter.number) }), ...(filter.contact && { contact: normal(filter.contact) }),
});

function result(caseId, query, filter, all, { limit = null, offset = 0 } = {}, found = [], limits = []) {
  const results = limit === null ? all : all.slice(offset, offset + limit);
  const empty = caseId !== data.mainCase.id;
  return {
    query, description: query, case_id: caseId, filter: filter && cleaned(filter), basis: "OBSERVED_RECORDS", result_count: all.length,
    call_count: query === "IMPORT_QUALITY" ? null : found.length, record_count: query === "IMPORT_QUALITY" ? null : lines(found),
    limit, offset, has_more: limit !== null && offset + limit < all.length, results,
    evidence_sources: empty ? [] : SOURCE.slice(0, 2).map((file) => ({
      evidence_id: file.id, run_id: data.runs.get(file.case_id).find((run) => run.evidence_id === file.id).id,
      original_filename: file.original_filename, relative_path: file.relative_path, source_sha256: file.sha256,
      records: found.flatMap((one) => one.records).filter((one) => one.evidence_id === file.id).length,
    })),
    searched: empty ? { files: 0, first_call_at: null, last_call_at: null }
      : { files: 2, first_call_at: calls[0].started_at, last_call_at: calls.at(-1).started_at },
    limitations: [
      ...(empty ? [note("NO_IMPORTED_CALLS")] : found.length === 0 && query !== "IMPORT_QUALITY" ? [note("NOTHING_FOUND")] : []),
      note("ONLY_IMPORTED_FILES"), note("NOT_PROOF"), ...limits,
    ],
  };
}

const own = (caseId, filter) => (caseId === data.mainCase.id ? search(filter) : []);
const nextDay = (day) => `${new Date(Date.parse(`${day}T00:00:00Z`) + 86_400_000).toISOString().slice(0, 10)}T00:00:00+05:30`;

const QUERIES = {
  "number-summary": (caseId, filter) => {
    const number = normal(filter.number);
    const found = own(caseId, filter);
    const partners = new Set(found.map((one) => (one.calling_number === number ? one.called_number : one.calling_number)));
    return result(caseId, "NUMBER_SUMMARY", filter, [{
      calls: found.length, ...tally(found, number), self_calls: 0, voice: found.filter((one) => kindOf(one) === "VOICE").length,
      sms: found.filter((one) => kindOf(one) === "SMS").length, unknown_kind: 0, total_duration_seconds: seconds(found), contacts: partners.size,
      active_days: new Set(found.map((one) => one.started_at.slice(0, 10))).size,
      first_call: found[0] ? shape(found[0], number) : null, last_call: found.length ? shape(found.at(-1), number) : null,
    }], {}, found, [note("DURATION_MISSING", found.filter((one) => one.duration_seconds === null).length)]);
  },
  contacts: (caseId, filter, page) => {
    const number = normal(filter.number);
    const found = own(caseId, filter);
    const groups = Object.entries(Object.groupBy(found, (one) => (one.calling_number === number ? one.called_number : one.calling_number)));
    return result(caseId, "CONTACTS", filter, groups.map(([contact, list]) => ({
      contact, calls: list.length, ...tally(list, number), self_calls: 0, total_duration_seconds: seconds(list),
      first_at: list[0].started_at, last_at: list.at(-1).started_at, supporting_filter: cleaned({ ...filter, contact }),
    })).sort((a, b) => b.calls - a.calls || a.contact.localeCompare(b.contact)), page, found);
  },
  calls: (caseId, filter, page) => {
    const found = own(caseId, filter);
    return result(caseId, "CALLS", filter, found.map((one) => shape(one, filter.number && normal(filter.number))), page, found);
  },
  days: (caseId, filter, page, busiest) => {
    const number = filter.number && normal(filter.number);
    const found = own(caseId, filter);
    const days = Object.entries(Object.groupBy(found, (one) => one.started_at.slice(0, 10))).map(([day, list]) => ({
      day, calls: list.length, incoming: null, outgoing: null, ...(number && tally(list, number)), self_calls: number ? 0 : null,
      total_duration_seconds: seconds(list), first_at: list[0].started_at, last_at: list.at(-1).started_at,
      supporting_filter: cleaned({ ...filter, start: `${day}T00:00:00+05:30`, end: nextDay(day) }),
    }));
    if (busiest) days.sort((a, b) => b.calls - a.calls || a.day.localeCompare(b.day));
    return result(caseId, "DAYS", filter, days, page, found);
  },
  "shared-numbers": (caseId, filter, page) => {
    const found = own(caseId, filter);
    const numbers = [...new Set(found.flatMap((one) => [one.calling_number, one.called_number]))];
    const shared = numbers.map((number) => {
      const list = found.filter((one) => [one.calling_number, one.called_number].includes(number));
      const all = list.flatMap((one) => one.records.map((line) => ({ ...line, at: one.started_at })));
      const files = Object.values(Object.groupBy(all, (one) => one.evidence_id)).map((group) => ({
        evidence_id: group[0].evidence_id, run_id: group[0].run_id, original_filename: group[0].original_filename, records: group.length,
        first_source_row: group[0].source_row, first_at: group[0].at, last_at: group.at(-1).at,
        supporting_filter: cleaned({ ...filter, number, evidence_id: group[0].evidence_id }),
      }));
      return { number, file_count: files.length, records: all.length, files };
    }).filter((one) => one.file_count > 1).sort((a, b) => b.records - a.records);
    return result(caseId, "SHARED_NUMBERS", null, shared, page, found, [note("SERVICE_NUMBERS_INCLUDED")]);
  },
};

function quality(caseId) {
  const runs = data.runs.get(caseId).filter((one) => one.record_type === "CDR");
  const used = runs.filter((one) => one.status === "SUCCEEDED" && !one.superseded_by);
  const add = (name) => used.reduce((sum, one) => sum + one[name], 0);
  const merge = (name) => used.reduce((all, one) => {
    for (const [code, count] of Object.entries(one[name])) all[code] = (all[code] ?? 0) + count;
    return all;
  }, {});
  return result(caseId, "IMPORT_QUALITY", null, [{
    files_in_use: used.length, files_replaced: runs.filter((one) => one.superseded_by).length, failed_attempts: runs.filter((one) => one.status === "FAILED").length,
    files_waiting: data.evidence.get(caseId).filter((one) => one.category === "CDR" && one.processing_status === "CONFIRMED").length,
    rows_read: add("rows_read"), rows_imported: add("rows_imported"), rows_rejected: add("rows_rejected"), rows_duplicate: add("rows_duplicate"),
    reject_reasons: merge("reject_reasons"), warnings: merge("warnings"),
  }]);
}

const recordSources = (caseId, ids) => result(caseId, "RECORD_SOURCES", null, ids.map((one) => data.sources.get(one)).filter(Boolean).map((view) => ({
  record_id: view.record_id, evidence_id: view.evidence_id, run_id: view.run_id, original_filename: view.original_filename, relative_path: view.relative_path,
  source_sha256: view.source_sha256, parser_version: view.parser_version, is_current: true, source_row: view.source_row, source_columns: view.source_columns,
  source_values: view.source_values, ...view.fields, warnings: view.warnings,
})));

// ----- assistant -------------------------------------------------------------------------

const MODELS = [["small", "Synthetic small", true], ["large", "Synthetic large", true], ["absent", "Synthetic absent", false]];
let modelId = "small";
const choices = () => MODELS.map(([id, name, installed]) => ({ id, display_name: name, tag: `synthetic-${id}:1b`, installed, selected: id === modelId, evaluated: false }));
const MODEL = { id: "small", display_name: "Synthetic small", name: "synthetic-model", digest: data.sha("synthetic-model"), prompt_version: "P-test", config_version: "C-test", evaluated: false };
const reason = (code) => ({ code, text: code });
const conversations = new Map(data.cases.map((one) => [one.id, []]));

function claim(metric, metricTa, value, filter, list, status = "VERIFIED", why = "RECALCULATED") {
  const words = Object.entries(filter).map(([name, part]) => `${name} ${part}`).join(", ");
  const checked = status === "VERIFIED"; // like the backend: no sentence for anything less
  return {
    kind: "CALCULATED_SUMMARY", status, text: "Taken from the imported call records.", measure: metric, measure_ta: metricTa,
    statement: !checked ? null : `In the imported records, ${metric}: ${value}. Searched: ${words || "all calls"}.`,
    statement_ta: !checked ? null : `இறக்குமதி செய்யப்பட்ட பதிவுகளில், ${metricTa}: ${value}. தேடப்பட்டது: ${words || "அனைத்து அழைப்புகளும்"}.`,
    explanation: [reason(why)], calculated_value: value, supporting_filter: cleaned(filter),
    citations: list.slice(0, 8).map((call) => {
      const view = data.sources.get(call.records[0].record_id);
      return {
        is_valid: true, problems: [], source: {
          reference: `${view.original_filename}:L${view.source_row}`, label: `${view.original_filename}, line ${view.source_row}`, evidence_id: view.evidence_id,
          run_id: view.run_id, record_id: view.record_id, original_filename: view.original_filename, evidence_sha256: view.source_sha256,
          source_row: view.source_row, is_current: true,
        },
      };
    }),
  };
}
const grounded = (caseId, claims, found) => ({
  case_id: caseId, origin: "AI", outcome: claims.every((one) => one.status === "VERIFIED") ? "ANSWERED" : "PARTLY_ANSWERED", refusal: null,
  summary: claims.filter((one) => one.status === "VERIFIED").map((one) => one.statement),
  status_counts: Object.fromEntries(Object.entries(Object.groupBy(claims, (one) => one.status)).map(([name, list]) => [name, list.length])),
  claims, missing_evidence: [note("FILES_NOT_IMPORTED", 1)], limitations: found.limitations,
  queries: [{
    query: found.query, filter: found.filter, result_count: found.result_count, call_count: found.call_count, record_count: found.record_count,
    searched: found.searched, evidence_sources: found.evidence_sources,
  }],
});

function answer(caseId, question, selected, previous) {
  const base = {
    question_id: data.id(6), case_id: caseId, outcome: "ANSWERED", understood: null, answer: null, result: null, refusal: null, notices: [], opens: null,
    records: null, document: null, ocr_confidence: null,
    model: MODEL, timing_ms: { plan: 2140, query: 48, verify: 61 },
  };
  const stop = (outcome, code, opens = null) => ({ ...base, outcome, refusal: reason(code), opens });
  const text = question.toLowerCase();
  if (/guilty|criminal|குற்றவாளி/.test(text)) return stop("REFUSED", "GUILT_OR_INTENT");
  if (/notice|letter|கடிதம்/.test(text)) {
    return {
      ...base, outcome: "OPENS_VIEW", opens: "DOCUMENTS",
      document: { template: "LETTER_TELECOM", language: "en", fields: { recipient: "The Nodal Officer\nBharti Airtel Limited", numbers: "+919000000101", period: "2026-03-01 to 2026-03-10" } },
    };
  }
  const records = recordAnswer(caseId, text);
  if (records) return { ...base, ...records };
  if (/bank|money|வங்கி|பணம்/.test(text)) return stop("REFUSED", "BANK_DATA", "PAYMENTS");
  if (/section|சட்ட/.test(text)) return { ...base, outcome: "OPENS_VIEW", opens: "LEGAL" };
  const understood = (values) => ({
    number: null, contact: null, first_day: null, last_day: null, daily_from: null, daily_to: null, direction: null, kind: null, unchecked: [], carried: [], ...values,
  });
  if (/original lines|அசல் வரி/.test(text)) {
    if (selected.length === 0) return stop("NEEDS_INPUT", "RECORDS_NOT_SELECTED");
    return { ...base, understood: understood({ tool: "RECORD_SOURCES" }), result: recordSources(caseId, selected) };
  }
  if (/how complete|முழுமை/.test(text)) return { ...base, understood: understood({ tool: "IMPORT_QUALITY" }), result: quality(caseId), notices: [reason("SYSTEM_COUNT")] };
  if (/more than one file|ஒன்றுக்கு மேற்பட்ட/.test(text)) {
    return { ...base, understood: understood({ tool: "SHARED_NUMBERS" }), result: QUERIES["shared-numbers"](caseId, {}, { limit: 50, offset: 0 }), notices: [reason("SYSTEM_COUNT")] };
  }
  if (/which day|எந்த நாளில்/.test(text)) {
    const found = QUERIES.days(caseId, {}, { limit: 50, offset: 0 }, true);
    const [top] = found.results;
    if (!top) return { ...base, outcome: "REFUSED", refusal: reason("NO_DATA"), result: found, understood: understood({ tool: "DAYS" }) };
    const same = { start: top.supporting_filter.start, end: top.supporting_filter.end };
    return {
      ...base, understood: understood({ tool: "DAYS" }), result: found, notices: [reason("LIST_SHORTENED")],
      answer: grounded(caseId, [
        claim("day with the most calls", "அதிக அழைப்புகள் இருந்த நாள்", top.day, {}, search(same)),
        claim("number of calls", "அழைப்புகளின் எண்ணிக்கை", top.calls, same, search(same)),
      ], found),
    };
  }
  const digits = /(?:\+?91)?[ ]?(9\d{4})[ ]?(\d{5})/.exec(question);
  const day = /\b(\d{1,2}) march\b|மார்ச் (\d{1,2})/i.exec(question);
  if (/who called|contact|most often|யார்|தொடர்பு/.test(text) && !digits) return stop("NEEDS_INPUT", "NUMBER_MISSING");
  const number = digits ? `+91${digits[1]}${digits[2]}` : day && previous?.number;
  if (!number) return stop("NOT_UNDERSTOOD", "NOT_UNDERSTOOD");
  const date = day ? `2026-03-${String(day[1] ?? day[2]).padStart(2, "0")}` : null;
  const filter = { number, ...(date && { start: `${date}T00:00:00+05:30`, end: nextDay(date) }) };
  const plan = understood({
    tool: "CONTACTS", number, first_day: date, last_day: date, carried: digits ? [] : ["number"], unchecked: /maybe|around|சுமார்/.test(text) ? ["days"] : [],
  });
  const found = QUERIES.contacts(caseId, filter, { limit: 50, offset: 0 });
  if (found.results.length === 0) return { ...base, outcome: "REFUSED", refusal: reason("NO_DATA"), result: found, understood: plan };
  const [top, second] = found.results;
  const claims = [
    claim("contact with the most calls", "அதிக அழைப்புகள் கொண்ட தொடர்பு எண்", top.contact, filter, search(top.supporting_filter)),
    claim("number of calls", "அழைப்புகளின் எண்ணிக்கை", top.calls, { ...filter, contact: top.contact }, search(top.supporting_filter)),
    ...(second ? [claim("number of calls", "அழைப்புகளின் எண்ணிக்கை", second.calls, { ...filter, contact: second.contact }, search(second.supporting_filter))] : []),
    ...(/often/.test(text) ? [claim("total duration in seconds", "மொத்த கால அளவு (வினாடிகள்)", seconds(search(top.supporting_filter)),
      { ...filter, contact: top.contact }, search(top.supporting_filter), "PARTIALLY_SUPPORTED", "CONTRADICTORY_RECORDS")] : []),
  ];
  const checked = grounded(caseId, claims, found);
  return {
    ...base, outcome: checked.outcome, result: found, answer: checked, understood: plan,
    notices: found.results.length > 2 ? [reason("LIST_SHORTENED")] : [],
  };
}

const conversationOf = (caseId, conversationId) => {
  const found = conversations.get(caseId).find((one) => one.view.id === conversationId);
  if (!found) throw denied();
  return found;
};
function addMessage(caseId, user, conversation, question, selected, language, at = new Date()) {
  const response = answer(caseId, question, selected, conversation.previous);
  if (response.understood?.number) conversation.previous = response.understood;
  const message = {
    id: data.id(7), position: conversation.messages.length + 1, question, asked_at: at.toISOString(), asked_by_name: user.display_name,
    language: language ?? (/[\u0b80-\u0bff]/.test(question) ? "ta" : "en"), response, evidence_replaced: false,
  };
  conversation.messages.push(message);
  if (conversation.view.title === "New conversation") conversation.view.title = question.slice(0, 80);
  Object.assign(conversation.view, { message_count: conversation.messages.length, last_message_at: message.asked_at });
  return message;
}
function newConversation(caseId, title, at = new Date()) {
  const conversation = {
    view: { id: data.id(8), title: title || "New conversation", created_at: at.toISOString(), last_message_at: null, message_count: 0, archived_at: null },
    messages: [], previous: null,
  };
  conversations.get(caseId).unshift(conversation);
  return conversation;
}
{
  const at = new Date(Date.UTC(2026, 11, 22, 12, 20));
  const earlier = newConversation(data.mainCase.id, null, at);
  addMessage(data.mainCase.id, data.users[0], earlier, "On which day were there the most calls?", [], "en", at);
}

// ----- documents ---------------------------------------------------------------------------

const LABELS = {
  recipient: ["To (name and address)", "பெறுநர் (பெயர், முகவரி)", true], numbers: ["Mobile numbers", "கைபேசி எண்கள்", true],
  accounts: ["Account numbers", "கணக்கு எண்கள்", true], records: ["Records requested", "கோரப்படும் பதிவுகள்", true], period: ["Period", "காலம்", false],
  legal_basis: ["Legal basis (typed by the officer)", "சட்ட அடிப்படை (அதிகாரி எழுத வேண்டும்)", true], reply_by: ["Reply needed by", "பதில் தேவைப்படும் தேதி", false],
  designation: ["Officer's designation", "அதிகாரியின் பதவி", false], subject: ["Subject", "பொருள்", false], message: ["Message", "செய்தி", true],
};
const SUGGESTED = { numbers: "+919000000102", accounts: "000555666777", period: "2026-03-01 to 2026-03-20" };
const fields = (...keys) => keys.map((key) => ({
  key, label_en: LABELS[key][0], label_ta: LABELS[key][1], multiline: LABELS[key][2], suggestion: SUGGESTED[key] ?? null,
}));
const templates = [
  { key: "CASE_REPORT", supplied: false, kind: "REPORT", name_en: "Case report", name_ta: "வழக்கு அறிக்கை", fields: [] },
  {
    key: "LETTER_TELECOM", supplied: false, kind: "LETTER", name_en: "Letter to a telecom operator", name_ta: "தொலைத்தொடர்பு நிறுவனத்துக்குக் கடிதம்",
    fields: fields("recipient", "numbers", "records", "period", "legal_basis", "reply_by", "designation"),
  },
  {
    key: "LETTER_BANK", supplied: false, kind: "LETTER", name_en: "Letter to a bank", name_ta: "வங்கிக்குக் கடிதம்",
    fields: fields("recipient", "accounts", "records", "period", "legal_basis", "reply_by", "designation"),
  },
  { key: "EMAIL_DRAFT", supplied: false, kind: "EMAIL", name_en: "Email draft", name_ta: "மின்னஞ்சல் வரைவு", fields: fields("recipient", "subject", "message", "designation") },
];
const documents = new Map(data.cases.map((one) => [one.id, []]));

function createDocument(one, user, body) {
  const template = templates.find((item) => item.key === body.template);
  if (!template) throw denied();
  const missing = template.fields.map((field) => field.key).filter((key) => !body.fields?.[key]?.trim());
  if (missing.length > 0) throw new Refusal(422, "missing_fields", missing.join(", "));
  const list = documents.get(one.id);
  const version = 1 + list.filter((item) => item.view.name === template.name_en).length;
  const language = body.language ?? "en";
  const formats = template.kind === "EMAIL" ? ["txt"] : ["docx", "pdf"];
  const view = {
    id: data.id(9), name: template.name_en, kind: template.kind, template: template.key, language, version, status: "DRAFT",
    created_at: new Date().toISOString(), created_by_name: user.display_name, reviewed_at: null, reviewed_by_name: null,
    fields: Object.fromEntries(template.fields.map((field) => [field.key, body.fields[field.key]])),
    files: formats.map((format) => ({
      file_format: format, filename: `${template.name_en.replace(/ /g, "_")}_v${version}_${language}_syn.${format}`,
      sha256: data.sha(`${template.key}${version}${format}`), size_bytes: 38_400,
    })),
  };
  const place = `${one.station}, ${one.district}`;
  const text = template.key === "CASE_REPORT"
    ? `CASE REPORT\n\nCrime number: ${one.crime_number}\nStation: ${place}\nDate of incident: ${one.incident_date}\n\n${one.description}\n\nThis document is a processed extract. Original files are preserved unaltered.\n\n${user.display_name}`
    : `23 December 2026\n\nTo\n${body.fields.recipient}\n\nRequest for records in crime number ${one.crime_number}\n\n${template.fields.filter(({ key }) => key !== "recipient").map((field) => `${field.label_en}: ${body.fields[field.key]}`).join("\n\n")}\n\n${user.display_name}\n${place}`;
  list.unshift({ view, text });
  return view;
}

// ----- routes ------------------------------------------------------------------------------------

const isAdmin = (user) => user.role === "ADMIN";
const assigned = new Map([[data.cases[1].id, [{ user_id: data.users[0].id, display_name: data.users[0].display_name, assigned_at: "2026-12-05T10:00:00+05:30" }]]]);
const accessible = (user) => data.cases.filter((one) => one.owner_id === user.id || (assigned.get(one.id) ?? []).some((item) => item.user_id === user.id));
const state = (session) => ({
  user_id: session.user.id, username: session.user.username, display_name: session.user.display_name, role: session.user.role, locked: session.locked,
  must_change_password: mustChange.has(session.user.id), idle_lock_minutes: idleMinutes, idle_seconds_left: idleMinutes * 60,
});
const page = (query, standard = 100) => ({ limit: Number(query.get("limit") ?? standard), offset: Number(query.get("offset") ?? 0) });
const slice = (list, { limit, offset }) => list.slice(offset, offset + limit);
const inside = (at, body) => (!body.start || moment(at) >= moment(body.start)) && (!body.end || moment(at) < moment(body.end));
const paymentView = ({ value_date: _unused, ...rest }) => rest;

function weak(password, user) {
  if (password.length < 12) throw new Refusal(422, "weak_password", "use 12 to 128 characters");
  if (password.toLowerCase().includes(user.username.toLowerCase())) throw new Refusal(422, "weak_password", "do not include your username");
}

function route(method, path, query, body, session, bearer) {
  const user = session?.user;
  const at = `${method} ${path}`;
  if (at === "GET /health") return [200, { status: "ok" }];
  if (at === "POST /auth/login") {
    const found = data.users.find((one) => one.username === body.username && one.is_active);
    if (!found || passwords.get(found.id) !== body.password) {
      record(null, "LOGIN", null, "DENIED");
      throw new Refusal(401, "invalid_credentials", "wrong username or password");
    }
    const created = { user: found, locked: false };
    const key = randomBytes(24).toString("base64url");
    sessions.set(key, created);
    record(found, "LOGIN");
    return [200, { session_token: key, session: state(created) }];
  }
  if (!session) throw new Refusal(401, "not_logged_in", "log in first");
  if (at === "GET /auth/session") return [200, state(session)];
  if (at === "POST /auth/lock") {
    session.locked = true;
    record(user, "SESSION_LOCKED");
    return [204];
  }
  if (at === "POST /auth/logout") {
    sessions.delete(bearer);
    record(user, "LOGOUT");
    return [204];
  }
  if (at === "POST /auth/unlock") {
    if (passwords.get(user.id) !== body.password) throw new Refusal(401, "invalid_credentials", "wrong password");
    session.locked = false;
    record(user, "SESSION_UNLOCKED");
    return [204];
  }
  if (session.locked) throw new Refusal(423, "session_locked", "the session is locked");
  if (at === "POST /auth/password") {
    if (passwords.get(user.id) !== body.current_password) throw new Refusal(401, "invalid_credentials", "wrong password");
    weak(body.new_password, user);
    if (body.new_password === body.current_password) throw new Refusal(422, "weak_password", "the new password must be different");
    passwords.set(user.id, body.new_password);
    mustChange.delete(user.id);
    record(user, "PASSWORD_CHANGED");
    return [204];
  }
  if (at === "GET /system/status") {
    return [200, {
      app_version: "0.1.0-test", database: { state: "READY", version: "18.1", schema_version: 11 }, storage: { data_free_bytes: 212_000_000_000, database_bytes: 48_300_000 },
      disk_encryption: "OFF", ocr: { engine: "RAPIDOCR_1_4_4_PPOCR_V4", min_confidence: ocrLimit },
    }];
  }
  if (mustChange.has(user.id)) throw new Refusal(403, "password_change_required", "change the password first");
  if (path.startsWith("/admin/")) {
    if (!isAdmin(user)) throw denied();
    return administration(at, query, body, user);
  }
  if (isAdmin(user)) throw denied();
  if (at === "GET /investigators") return [200, data.users.filter((one) => one.role === "IO" && one.is_active).map(({ id, display_name, username }) => ({ id, display_name, username }))];
  if (at === "GET /assistant/status") return [200, { state: modelState, model: modelState === "NOT_CONFIGURED" ? null : { ...MODEL, id: modelId, display_name: MODELS.find(([id]) => id === modelId)[1] }, models: choices() }];
  if (at === "POST /assistant/prepare") return [202, null];
  if (at === "GET /overview") {
    const mine = accessible(user);
    const files = mine.flatMap((one) => data.evidence.get(one.id));
    const count = (...names) => files.filter((one) => names.includes(one.processing_status)).length;
    return [200, {
      cases: mine.length, open_cases: mine.filter((one) => one.status === "OPEN").length, evidence_files: files.length,
      waiting_files: count("REGISTERED", "CONFIRMED", "NEEDS_OCR"), failed_files: count("FAILED"),
      to_do: mine.filter((one) => one.status === "OPEN").map((one) => {
        const own = (...names) => data.evidence.get(one.id).filter((file) => names.includes(file.processing_status)).length;
        return { case_id: one.id, crime_number: one.crime_number, waiting: own("REGISTERED", "CONFIRMED"), unread: own("NEEDS_OCR"), failed: own("FAILED") };
      }).filter((one) => one.waiting + one.unread + one.failed > 0),
      recent: audit.filter((one) => mine.some((item) => item.id === one.case_id)).toReversed().slice(0, 8)
        .map(({ seq, occurred_at, actor_name, action, outcome, target_type, case_id }) => ({
          seq, occurred_at, actor_name, action, outcome, target_type, case_id, crime_number: mine.find((one) => one.id === case_id).crime_number,
        })),
    }];
  }
  if (at === "GET /cases") return [200, accessible(user)];
  if (at === "POST /cases") {
    const now = new Date().toISOString();
    const one = { id: data.id(2), owner_id: user.id, description: "", ...body, status: "OPEN", evidence_folder: null, created_at: now, updated_at: now, last_activity_at: now };
    data.cases.push(one);
    for (const map of [data.evidence, data.runs, conversations, documents]) map.set(one.id, []);
    record(user, "CASE_CREATED", one.id);
    return [201, one];
  }
  if (at === "POST /document-templates") {
    const format = body.path.split(".").at(-1).toLowerCase();
    if ((format === "txt") !== (body.kind === "EMAIL") || !["docx", "txt"].includes(format)) throw new Refusal(422, "template_format", "this template cannot be used");
    if (body.path.includes("links")) throw new Refusal(422, "template_has_links", "this template cannot be used");
    const key = data.id(9);
    templates.push({ key, supplied: true, kind: body.kind, name_en: body.name, name_ta: body.name, fields: fields("recipient", "designation") });
    record(user, "TEMPLATE_ADDED");
    return [201, { id: key }];
  }
  const match = /^\/cases\/([0-9a-f-]{36})(\/.*)?$/.exec(path);
  const one = match && accessible(user).find((item) => item.id === match[1]);
  if (!one) throw denied();
  return caseRoute(method, match[2] ?? "", query, body, user, one);
}

function administration(at, query, body, user) {
  if (at === "GET /admin/users") return [200, data.users.map(({ mustChange: _unused, ...rest }) => rest)];
  if (at === "POST /admin/users") {
    if (!/^[a-z0-9._-]{3,64}$/i.test(body.username)) throw conflict("use 3 to 64 letters a-z, digits, dots, dashes or underscores");
    if (data.users.some((one) => one.username === body.username)) throw conflict("this username is already in use");
    weak(body.temporary_password, body);
    const created = { id: data.id(), username: body.username, display_name: body.display_name, role: body.role, is_active: true, created_at: new Date().toISOString() };
    data.users.push(created);
    passwords.set(created.id, body.temporary_password);
    mustChange.add(created.id);
    record(user, "USER_CREATED");
    return [201, { id: created.id }];
  }
  if (at === "POST /admin/settings/idle-lock") {
    if (!(body.minutes >= 1 && body.minutes <= 480)) throw conflict("choose between 1 and 480 minutes");
    idleMinutes = body.minutes;
    record(user, "IDLE_LOCK_CHANGED");
    return [204];
  }
  if (at === "POST /admin/settings/ocr-confidence") {
    if (!(body.percent >= 50 && body.percent <= 100)) throw conflict("choose between 50 and 100 percent");
    ocrLimit = body.percent;
    record(user, "OCR_CONFIDENCE_CHANGED");
    return [204];
  }
  if (at === "GET /admin/settings/assistant-model") return [200, choices()];
  if (at === "POST /admin/settings/assistant-model") {
    const one = choices().find((item) => item.id === body.model_id);
    if (!one) throw conflict("choose a model from the list");
    if (!one.installed) throw conflict("this model is not downloaded on this computer");
    modelId = one.id;
    record(user, "ASSISTANT_MODEL_CHANGED");
    return [204];
  }
  if (at === "GET /admin/audit") {
    const [action, outcome] = [query.get("action"), query.get("outcome")];
    const found = audit.filter((one) => (!action || one.action === action) && (!outcome || one.outcome === outcome)).toReversed();
    return [200, { events: slice(found, page(query)), total: found.length, actions: [...new Set(audit.map((one) => one.action))].sort() }];
  }
  if (at === "GET /admin/audit/verify") return [200, { intact: true, checked: audit.length, first_problem: null }];
  if (at === "POST /admin/audit/export") {
    record(user, "AUDIT_EXPORTED");
    return [200, { path: "C:\\Synthetic\\exports\\audit-log-20261223-090000-a1b2c3.csv", sha256: data.sha("audit"), events: audit.length, intact: true }];
  }
  if (at === "POST /admin/anonymised-export") {
    record(user, "ANONYMISED_EXPORT");
    return [200, {
      path: "C:\\Synthetic\\exports\\anonymised-20261223-090000-d4e5f6.jsonl", sha256: data.sha("anonymised"), records: { CDR: 170, BANK_STATEMENT: 9 },
      sample: [
        { type: "CDR", calling_number: "PHONE-1f0c9a2b7d3e4f50", called_number: "PHONE-77aa01c2d3e4f5b6", started_at: "2021-08-14T09:10:00+05:30", duration_seconds: 64, call_type: "VOICE_OUT", imei: "IMEI-0a1b2c3d4e5f6071" },
        { type: "BANK_STATEMENT", account_number: "ACCOUNT-90ab12cd34ef56a7", debit_paise: 9_000_000, credit_paise: null, channel: "IMPS", transaction_at: "2021-08-14T11:42:30+05:30" },
      ],
    }];
  }
  const match = /^POST \/admin\/users\/([0-9a-f-]{36})\/(active|password)$/.exec(at);
  const target = match && data.users.find((one) => one.id === match[1]);
  if (!target) throw denied();
  if (match[2] === "active") {
    if (target === user && !body.active) throw conflict("you cannot deactivate your own account");
    target.is_active = body.active;
    record(user, body.active ? "USER_ACTIVATED" : "USER_DEACTIVATED");
  } else {
    weak(body.temporary_password, target);
    passwords.set(target.id, body.temporary_password);
    mustChange.add(target.id);
    record(user, "PASSWORD_RESET");
  }
  return [204];
}

function scan(one) {
  const known = data.evidence.get(one.id).length;
  if (known > 0) return { new: 0, unchanged: known, changed: [], missing: [], unreadable: [] };
  data.addFile(one.id, "cdr_9000000101_march.csv", { category: "CDR", size: 61_402 });
  data.addFile(one.id, "statement.xlsx", { category: "BANK_STATEMENT", type: "EXCEL", size: 33_871 });
  data.addFile(one.id, "photo.jpg", { status: "UNSUPPORTED", type: "IMAGE", size: 812_000, reason: "UNKNOWN_FORMAT" });
  return { new: 3, unchanged: 0, changed: [], missing: [], unreadable: [{ relative_path: "open_in_excel.xlsx", reason: "CANNOT_BE_READ" }] };
}

async function importFile(one, file, body, user) {
  await through(begin(user, one.id, "IMPORT", "CHECKING_FILE", file.id), [
    { step: "CHECKING_FILE" }, { step: "READING_ROWS", done: 60 }, { step: "READING_ROWS", done: 110 }, { step: "SAVING", done: 0, total: 122 },
  ], "TN_MOCK_IMPORT");
  if (file.processing_status !== "CONFIRMED") throw conflict(`a file with status ${file.processing_status} cannot be imported`);
  if (file.category === "OTHER" || !file.category) throw conflict("only call records, internet sessions, subscriber forms and bank statements can be imported yet");
  const earlier = data.runs.get(one.id).find((run) => run.relative_path === file.relative_path && run.status === "SUCCEEDED" && !run.superseded_by);
  if (earlier && !body.replace_earlier_version) throw conflict("an earlier version of this file is already imported", "earlier_version_imported");
  const now = new Date().toISOString();
  const run = data.addRun(file, {
    rows_read: 125, rows_imported: 122, rows_rejected: 2, rows_duplicate: 1, started_at: now, finished_at: now,
    reject_reasons: { INVALID_DURATION: 2, DUPLICATE_ROW: 1 }, warnings: { TIME_ZONE_ASSUMED: 1 }, warning_count: 1,
  });
  data.rejects.set(run.id, [
    { source_row: 12, reason: "INVALID_DURATION", field: "duration_seconds", duplicate_of: null },
    { source_row: 30, reason: "DUPLICATE_ROW", field: null, duplicate_of: 29 },
    { source_row: 64, reason: "INVALID_DURATION", field: "duration_seconds", duplicate_of: null },
  ]);
  if (earlier) earlier.superseded_by = run.id;
  file.processing_status = "PROCESSED";
  return run;
}

function timeline(body) {
  const number = body.number && normal(body.number);
  const pick = (item, names) => Object.fromEntries(names.map((name) => [name, item[name] ?? null]));
  return [
    ...search({ start: body.start, end: body.end, number }).map((call) => ({
      at: call.started_at, kind: kindOf(call) === "SMS" ? "SMS" : "CALL", has_time: true, source: data.referenceOf(call.records[0].record_id),
      details: {
        ...pick(call, ["calling_number", "called_number", "duration_seconds"]), call_type: call.type,
        cell_id: call.records[0].cell_id, tower_location: call.records[0].tower_location,
      },
    })),
    ...data.sessions.filter((item) => inside(item.started_at, body) && (!number || item.subscriber === number)).map((item) => ({
      at: item.started_at, kind: "SESSION", has_time: true, source: item.source,
      details: pick(item, ["subscriber", "public_ip", "public_port", "destination_ip", "destination_port", "ended_at", "upload_bytes", "download_bytes"]),
    })),
    ...data.payments.filter((item) => inside(item.transaction_at, body) && (!number || item.description.includes(number.slice(-10)))).map((item) => ({
      at: item.transaction_at, kind: "PAYMENT", has_time: item.has_time, source: item.source,
      details: pick(item, ["account_number", "description", "reference", "counterparty_account", "counterparty_name", "debit_paise", "credit_paise", "channel"]),
    })),
  ].filter((item) => body.kinds.includes(item.kind)).sort((a, b) => a.at.localeCompare(b.at));
}

function profile(caseId, body, limits) {
  const number = normal(body.number);
  const main = caseId === data.mainCase.id;
  const [summary] = QUERIES["number-summary"](caseId, { ...body, number }).results;
  const contacts = QUERIES.contacts(caseId, { ...body, number }, { limit: 500, offset: 0 }).results;
  const used = main ? data.sessions.filter((item) => item.subscriber === number && inside(item.started_at, body)) : [];
  const paid = main ? data.payments.filter((item) => item.description.includes(number.slice(-10)) && inside(item.transaction_at, body)) : [];
  return {
    number, calls: {
      calls: summary.calls, incoming: summary.incoming, outgoing: summary.outgoing, sms: summary.sms, total_duration_seconds: summary.total_duration_seconds,
      first_at: summary.first_call?.started_at ?? null, last_at: summary.last_call?.started_at ?? null, active_days: summary.active_days,
      unique_contacts: summary.contacts, repeat_contacts: contacts.filter((item) => item.calls > 1).length,
      top_contacts: contacts.slice(0, 5).map((item) => ({ contact: item.contact, calls: item.calls })),
    },
    subscribers: (main ? data.forms : []).filter((item) => item.phone === number).map(({ phone: _phone, point_of_sale: _place, ...item }) => item),
    sessions: {
      sessions: used.length, first_at: used[0]?.started_at ?? null, last_at: used.at(-1)?.started_at ?? null, public_ips: [...new Set(used.map((item) => item.public_ip))],
      upload_bytes: used.reduce((sum, item) => sum + item.upload_bytes, 0), download_bytes: used.reduce((sum, item) => sum + item.download_bytes, 0),
    },
    payments: paid.map(paymentView), payment_count: paid.length, other_cases: main ? data.otherCasesOf(number) : [],
    limitations: [...limits, note("NOT_PROOF"), ...(paid.length ? [note("PAYMENTS_BY_TEXT")] : [])],
  };
}

async function caseRoute(method, rest, query, body, user, one) {
  const at = `${method} ${rest}`;
  const main = one.id === data.mainCase.id;
  const log = (action) => {
    record(user, action, one.id);
    one.last_activity_at = new Date().toISOString();
  };
  const ownerOnly = () => {
    if (one.owner_id !== user.id) throw denied();
  };
  const files = data.evidence.get(one.id);
  const only = [note("ONLY_IMPORTED_FILES")];
  switch (at) {
    case "GET ":
      await wait("TN_MOCK_CASE");
      return [200, one];
    case "GET /activity": return [200, [...activities].filter((item) => item.user === user.id && item.caseId === one.id).map((item) => item.view)];
    case "PATCH ":
      ownerOnly();
      Object.assign(one, body);
      log("CASE_CORRECTED");
      return [200, one];
    case "POST /status":
      ownerOnly();
      if (one.status === body.status) throw conflict(`case is already ${body.status}`);
      one.status = body.status;
      log("CASE_STATUS_CHANGED");
      return [204];
    case "GET /history": return [200, slice(history(one.id), page(query))];
    case "GET /assignments": return [200, assigned.get(one.id) ?? []];
    case "POST /assignments": {
      const target = data.users.find((item) => item.id === body.user_id);
      assigned.set(one.id, [...(assigned.get(one.id) ?? []), { user_id: target.id, display_name: target.display_name, assigned_at: new Date().toISOString() }]);
      log("CASE_ASSIGNED");
      return [204];
    }
    case "POST /folder":
      ownerOnly();
      if (one.evidence_folder) throw conflict("this case already has an evidence folder");
      if (body.path.startsWith("\\\\")) throw conflict("choose a folder on this computer or a connected drive");
      one.evidence_folder = body.path;
      log("EVIDENCE_FOLDER_SET");
      return [200, scan(one)];
    case "POST /scan":
      log("FOLDER_SCANNED");
      return [200, scan(one)];
    case "GET /evidence": return [200, files];
    case "POST /evidence/confirm":
      for (const id of body.evidence_ids) {
        const file = files.find((item) => item.id === id);
        if (!["REGISTERED", "FAILED"].includes(file?.processing_status)) throw conflict(`evidence cannot change from ${file?.processing_status} to CONFIRMED`);
        file.processing_status = "CONFIRMED";
      }
      log("EVIDENCE_CONFIRMED");
      return [204];
    case "GET /imports": return [200, data.runs.get(one.id)];
    case "GET /queries/import-quality": return [200, quality(one.id)];
    case "GET /conversations":
      return [200, conversations.get(one.id).map((item) => item.view).filter((item) => Boolean(item.archived_at) === (query.get("archived") === "true"))];
    case "POST /conversations": return [201, newConversation(one.id, body.title).view];
    case "POST /feedback":
      log("ANSWER_RATED");
      return [204];
    case "GET /links": return [200, main ? data.links : []];
    case "GET /guidance": return [200, main ? data.steps : []];
    case "GET /summary": return [200, {
      files: files.map((file) => {
        const run = data.runs.get(one.id).find((item) => item.evidence_id === file.id);
        return {
          evidence_id: file.id, original_filename: file.original_filename, sha256: file.sha256, category: file.category, processing_status: file.processing_status,
          rows_imported: run?.rows_imported ?? 0, rows_rejected: run?.rows_rejected ?? 0,
        };
      }),
      first_at: main ? data.payments[0].transaction_at : null, last_at: main ? calls.at(-1).started_at : null,
      counts: main ? { CDR: lines(calls), IPDR: 8, BANK_STATEMENT: 9 } : { CDR: 0, IPDR: 0, BANK_STATEMENT: 0 },
      leads: main ? data.leads : [], links: main ? data.links : [], next_steps: main ? data.steps : [], limitations: [note("LEADS_ONLY"), ...only],
    }];
    case "POST /indicators":
      log("LEADS_VIEWED");
      return [200, {
        leads: main ? data.leads.filter((lead) => body.types.includes(lead.type)) : [], rules: { ...RULES, ...body.rules },
        limitations: [note("LEADS_ONLY"), ...only, note("IP_SHARED_BY_OPERATOR")],
      }];
    case "POST /sources": {
      const found = body.record_ids.map((id) => data.sources.get(id));
      if (found.some((item) => !item || item.case_id !== one.id || item.record_type !== body.record_type)) throw denied();
      log("SOURCES_VIEWED");
      return [200, found];
    }
    case "POST /transactions": {
      const found = (main ? data.payments : []).filter((item) => inside(item.transaction_at, body) && (!body.account || item.account_number === body.account) &&
        (!body.side || (body.side === "DEBIT" ? item.debit_paise : item.credit_paise) !== null) && (!body.min_paise || (item.debit_paise ?? item.credit_paise) >= body.min_paise));
      const sum = (name) => found.reduce((total, item) => total + (item[name] ?? 0), 0);
      return [200, {
        results: slice(found, { limit: 100, offset: 0, ...body }).map(paymentView), total: found.length,
        debit_paise: sum("debit_paise"), credit_paise: sum("credit_paise"), limitations: only,
      }];
    }
    case "POST /timeline": {
      const events = main ? timeline(body) : [];
      log("TIMELINE_VIEWED");
      const groups = Object.values(Object.groupBy(events, (item) => `${item.at.slice(0, 10)} ${item.kind}`));
      return [200, {
        events: slice(events, { limit: 100, offset: 0, ...body }), total: events.length,
        by_day: groups.map((list) => ({ day: list[0].at.slice(0, 10), kind: list[0].kind, count: list.length })),
        limitations: [...only, note("PAYMENT_TIME_MISSING")],
      }];
    }
    case "POST /profile":
      log("PROFILE_VIEWED");
      return [200, profile(one.id, body, only)];
    case "GET /legal":
      log("LEGAL_REFERENCES_VIEWED");
      return [200, {
        advisory_en: "Advisory only. The Legal Cell must verify every provision before it is used. The facts named here are leads and do not prove an offence.",
        advisory_ta: "இது ஆலோசனை மட்டுமே. பயன்படுத்தும் முன் ஒவ்வொரு பிரிவையும் சட்டப் பிரிவு சரிபார்க்க வேண்டும். இங்கு உள்ள தகவல்கள் குற்றத்தை நிரூபிக்கவில்லை.",
        suggestions: !main ? [] : [
          {
            act: "Synthetic Example Act, 2000", section: "12", heading: "Example heading", summary: "Synthetic example of a summary, not a real provision.", reviewed: false,
            facts: [data.leads[1]].map(({ text_en, text_ta, records }) => ({ text_en, text_ta, records })),
          },
          {
            act: "Synthetic Procedure Act, 2001", section: "34", heading: "Example of a request for records", summary: "Second synthetic example, not a real provision.", reviewed: false,
            facts: data.steps.slice(0, 2).map(({ text_en, text_ta, records }) => ({ text_en, text_ta, records })),
          },
        ],
      }];
    case "GET /document-templates": return [200, templates];
    case "GET /documents": return [200, documents.get(one.id).map((item) => item.view)];
    case "POST /documents": {
      const created = createDocument(one, user, body);
      log("DOCUMENT_GENERATED");
      return [201, created];
    }
    case "POST /documents/open-folder":
      if (documents.get(one.id).length === 0) throw conflict("no document has been created for this case yet");
      return [204]; // the test version opens nothing
    default:
  }
  let match = /^POST \/queries\/(number-summary|contacts|calls|days|shared-numbers)$/.exec(at);
  if (match) {
    log("CASE_QUERIED");
    return [200, QUERIES[match[1]](one.id, body, page(query, 50), query.get("busiest_first") === "true")];
  }
  match = /^POST \/assignments\/([0-9a-f-]{36})\/revoke$/.exec(at);
  if (match) {
    assigned.set(one.id, (assigned.get(one.id) ?? []).filter((item) => item.user_id !== match[1]));
    log("CASE_ASSIGNMENT_REVOKED");
    return [204];
  }
  match = /^POST \/evidence\/([0-9a-f-]{36})\/(category|verify|import)$/.exec(at);
  if (match) {
    const file = files.find((item) => item.id === match[1]);
    if (!file) throw denied();
    if (match[2] === "verify") return [200, { matches_original: true }];
    if (match[2] === "import") {
      const run = await importFile(one, file, body ?? {}, user);
      log("EVIDENCE_IMPORTED");
      return [200, run];
    }
    file.category = body.category;
    log("EVIDENCE_CATEGORY_CORRECTED");
    return [204];
  }
  if (at === "POST /assistant/cancel") {
    for (const running of activities) if (running.user === user.id && running.caseId === one.id && running.view.work === "QUESTION") running.cancelled = true;
    return [204];
  }
  match = /^(GET|POST) \/evidence\/([0-9a-f-]{36})\/ocr(\/stop|\/picture|\/review)?$/.exec(at);
  if (match) {
    const file = files.find((item) => item.id === match[2]);
    if (!file) throw denied();
    const run = (steps) => through(begin(user, one.id, "OCR", "CHECKING_FILE", file.id), steps, "TN_MOCK_OCR");
    if (match[1] === "POST") log(match[3] === "/review" ? "OCR_REVIEWED" : "OCR_RUN");
    return ocrRoute(match[1], match[3] ?? "", file, { page: Number(query.get("page")), body, run, limit: ocrLimit, name: user.display_name, conflict });
  }
  match = /^GET \/imports\/([0-9a-f-]{36})(\/rejects)?$/.exec(at);
  if (match) return [200, match[2] ? slice(data.rejects.get(match[1]) ?? [], page(query)) : data.runs.get(one.id).find((run) => run.id === match[1])];
  match = /^(PATCH|GET|POST) \/conversations\/([0-9a-f-]{36})(\/messages|\/questions)?$/.exec(at);
  if (match) {
    const conversation = conversationOf(one.id, match[2]);
    if (match[1] === "PATCH") {
      if (body.title) conversation.view.title = body.title;
      if (typeof body.archived === "boolean") conversation.view.archived_at = body.archived ? new Date().toISOString() : null;
      return [200, conversation.view];
    }
    if (match[1] === "GET") return [200, conversation.messages];
    if (body.question === "/crash") process.exit(9); // for the test of a lost engine
    if (modelState !== "READY" && !recordAnswer(one.id, body.question.toLowerCase())) throw new Refusal(503, "ai_unavailable", "the assistant is not available; the search forms still work");
    log("ASSISTANT_ASKED");
    await through(begin(user, one.id, "QUESTION", "UNDERSTANDING", conversation.view.id), ["UNDERSTANDING", "CHOOSING", "SEARCHING", "CHECKING", "SAVING"].map((step) => ({ step })), "TN_MOCK_DELAY");
    log("ASSISTANT_ANSWERED");
    return [201, addMessage(one.id, user, conversation, body.question, body.selected_record_ids ?? [], body.language)];
  }
  match = /^(GET|POST) \/documents\/([0-9a-f-]{36})\/(preview|review)$/.exec(at);
  const document = match && documents.get(one.id).find((item) => item.view.id === match[2]);
  if (document && match[3] === "preview") {
    return [200, { text: document.text, intact: Object.fromEntries(document.view.files.map((file) => [file.file_format, true])) }];
  }
  if (document) {
    if (document.view.status === "REVIEWED") throw conflict("this document is already reviewed");
    Object.assign(document.view, { status: "REVIEWED", reviewed_at: new Date().toISOString(), reviewed_by_name: user.display_name });
    log("DOCUMENT_REVIEWED");
    return [200, document.view];
  }
  return [404, { detail: "Not Found" }];
}

const RULES = {
  night_from: "23:00:00", night_to: "05:00:00", min_night_calls: 3, spike_factor: 3, min_spike_calls: 10, forward_seconds: 10, min_forwarded: 2,
  rapid_minutes: 60, rapid_percent: 80, min_rapid_rupees: 1000, round_rupees: 1000, min_round_rupees: 10_000, near_minutes: 15,
};

const server = http.createServer((request, response) => {
  const chunks = [];
  request.on("data", (chunk) => chunks.push(chunk));
  request.on("end", async () => {
    const send = (status, body) => {
      response.writeHead(status, { "Content-Type": "application/json" }).end(body === undefined ? "" : JSON.stringify(body));
    };
    if (request.headers["x-sidecar-token"] !== token) return send(401, { detail: "unauthorised" });
    const url = new URL(request.url, "http://127.0.0.1");
    const bearer = request.headers.authorization?.replace(/^Bearer /, "");
    try {
      const text = Buffer.concat(chunks).toString("utf8");
      const [status, body] = await route(request.method, url.pathname, url.searchParams, text ? JSON.parse(text) : undefined, sessions.get(bearer), bearer);
      return send(status, body);
    } catch (problem) {
      if (problem instanceof Refusal) return send(problem.status, { code: problem.code, detail: problem.detail });
      console.error(problem);
      return send(500, { detail: "Internal Server Error" });
    }
  });
});
server.listen(0, "127.0.0.1", () => {
  process.stdout.write(`${JSON.stringify({ event: "ready", host: "127.0.0.1", port: server.address().port, token })}\n`);
});
process.stdin.resume();
process.stdin.on("end", () => process.exit(0));
process.stdin.on("error", () => process.exit(0));
