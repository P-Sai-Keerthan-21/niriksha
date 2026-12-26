// SYNTHETIC data only: numbers +91 90000 00xxx, documentation IP ranges, invented names.
import { createHash } from "node:crypto";

let counter = 0;
/** Ids are the same in every run, so that pictures and tests can be compared. */
export const id = (kind = 1) => {
  counter += 1;
  return `00000000-000${kind}-4000-8000-${String(counter).padStart(12, "0")}`;
};
export const sha = (text) => createHash("sha256").update(text).digest("hex");
const two = (n) => String(n).padStart(2, "0");
export const phone = (n) => `+919000000${n}`;
const local = (number) => number.replace("+91", "");

export const PASSWORD = "synthetic test password";
export const users = [
  { id: id(), username: "kavitha.test", display_name: "Kavitha (test officer)", role: "IO", is_active: true, created_at: "2026-11-02T09:00:00+05:30" },
  { id: id(), username: "arun.test", display_name: "Arun (test officer)", role: "IO", is_active: true, created_at: "2026-11-02T09:05:00+05:30" },
  { id: id(), username: "new.test", display_name: "Meena (test officer)", role: "IO", is_active: true, created_at: "2026-12-01T10:00:00+05:30", mustChange: true },
  { id: id(), username: "admin.test", display_name: "Test administrator", role: "ADMIN", is_active: true, created_at: "2026-11-01T09:00:00+05:30" },
  { id: id(), username: "left.test", display_name: "Selvam (test officer)", role: "IO", is_active: false, created_at: "2026-11-03T09:00:00+05:30" },
];
const [kavitha, arun] = users;

export const cases = [
  {
    id: id(2), owner_id: kavitha.id, crime_number: "SYN 014/2026", incident_date: "2026-03-04", station: "Test Cyber Crime Station", district: "Chennai",
    description: "Synthetic example. A caller posed as a bank employee and asked the complainant to share a one-time password. Money left the account within the hour.",
    status: "OPEN", evidence_folder: "D:\\Synthetic evidence\\SYN 014-2026", created_at: "2026-12-01T10:12:00+05:30", updated_at: "2026-12-20T16:40:00+05:30", last_activity_at: "2026-12-22T18:05:00+05:30",
  },
  {
    id: id(2), owner_id: arun.id, crime_number: "SYN 009/2026", incident_date: "2026-02-11", station: "Test Cyber Crime Station", district: "Coimbatore",
    description: "Synthetic example. Job offer with an advance payment.", status: "OPEN", evidence_folder: "D:\\Synthetic evidence\\SYN 009-2026",
    created_at: "2026-11-18T11:00:00+05:30", updated_at: "2026-12-11T12:20:00+05:30", last_activity_at: "2026-12-19T12:20:00+05:30",
  },
  {
    id: id(2), owner_id: kavitha.id, crime_number: "SYN 002/2026", incident_date: "2026-01-08", station: "Test Cyber Crime Station", district: "Madurai",
    description: "", status: "CLOSED", evidence_folder: null, created_at: "2026-11-05T09:30:00+05:30", updated_at: "2026-11-28T15:00:00+05:30", last_activity_at: "2026-11-28T15:00:00+05:30",
  },
];
const [main, other] = cases;

export const evidence = new Map(cases.map((one) => [one.id, []]));
export const runs = new Map(cases.map((one) => [one.id, []]));

export function addFile(caseId, name, values = {}) {
  const file = {
    id: id(3), case_id: caseId, original_filename: name, relative_path: values.folder ? `${values.folder}/${name}` : name,
    file_format: name.split(".").at(-1), size_bytes: values.size ?? 48_213, sha256: sha(name + (values.version ?? "")),
    file_type: values.type ?? "CSV", category: values.category ?? null, source_modified_at: "2026-11-30T17:20:00+05:30", provenance_note: null,
    ingested_at: "2026-12-01T10:20:00+05:30", ingested_by: kavitha.id, processing_status: values.status ?? "REGISTERED", status_reason: values.reason ?? null,
  };
  evidence.get(caseId).push(file);
  return file;
}

export function addRun(file, values = {}) {
  const run = {
    id: id(4), case_id: file.case_id, evidence_id: file.id, original_filename: file.original_filename, relative_path: file.relative_path,
    record_type: file.category, source_sha256: file.sha256, parser_version: `${file.category}-1`, imported_by: kavitha.id,
    started_at: "2026-12-02T11:00:00+05:30", finished_at: "2026-12-02T11:00:04+05:30", status: "SUCCEEDED", failure_code: null, failure_fields: [],
    header_row: 4, rows_read: 0, rows_imported: 0, rows_rejected: 0, rows_duplicate: 0, warning_count: 0, warnings: {}, reject_reasons: {},
    sample_rejects: [], superseded_by: null, ...values,
  };
  runs.get(file.case_id).push(run);
  return run;
}

const files = {
  a: addFile(main.id, "cdr_9000000101_march.csv", { category: "CDR", status: "PROCESSED", size: 61_402, folder: "Operator A" }),
  b: addFile(main.id, "cdr_9000000102_march.xlsx", { category: "CDR", status: "PROCESSED", type: "EXCEL", size: 88_120, folder: "Operator B" }),
  ip: addFile(main.id, "ipdr_march.csv", { category: "IPDR", status: "PROCESSED", size: 20_233, folder: "Operator A" }),
  caf: addFile(main.id, "subscriber_forms.pdf", { category: "CAF", status: "PROCESSED", type: "PDF_TEXT", size: 140_002, folder: "Operator A" }),
  bank: addFile(main.id, "statement_000111222333.xlsx", { category: "BANK_STATEMENT", status: "PROCESSED", type: "EXCEL", size: 33_871, folder: "Bank" }),
};
export const newer = addFile(main.id, "cdr_9000000101_march.csv", { category: "CDR", status: "CONFIRMED", size: 62_044, folder: "Operator A", version: 2 });
const toCheck = addFile(main.id, "cdr_9000000103_march.csv", { category: "CDR", size: 1_204_511, folder: "Operator B" });
const broken = addFile(main.id, "cdr_old_format.txt", { category: "CDR", status: "FAILED", type: "TEXT", size: 9_120, folder: "Operator B" });
export const scanned = addFile(main.id, "complaint_scan.pdf", { category: "BANK_STATEMENT", status: "NEEDS_OCR", type: "PDF_SCANNED", size: 2_411_032, reason: "NO_TEXT_LAYER" });
addFile(main.id, "screenshot.png", { status: "UNSUPPORTED", type: "IMAGE", size: 402_100, reason: "UNKNOWN_FORMAT" });
addFile(main.id, "chat_export.txt", { status: "CONFIRMED", type: "TEXT", category: "OTHER", size: 5_310 });
const otherCdr = addFile(other.id, "cdr_9000000140.csv", { category: "CDR", status: "PROCESSED" });
const otherBank = addFile(other.id, "statement_000555666777.csv", { category: "BANK_STATEMENT", status: "PROCESSED" });
addRun(broken, { status: "FAILED", failure_code: "MISSING_COLUMN", failure_fields: ["called_number", "call_datetime"], header_row: 1 });

// ----- records ---------------------------------------------------------------

const CDR_COLUMNS = ["Calling No", "Called No", "Call Date", "Call Time", "Dur(s)", "Call Type", "IMEI", "Cell ID", "Tower Address"];
export const calls = [];
export const sources = new Map();
const TOWERS = [
  ["TST-1001-1", "Test Tower 1, Anna Nagar (synthetic)"], ["TST-1002-3", "Test Tower 2, Guindy (synthetic)"],
  ["TST-2001-2", "Test Tower 3, Tambaram (synthetic)"],
];

const runA = addRun(files.a, {
  rows_rejected: 3, rows_duplicate: 2, warning_count: 14,
  warnings: { DURATION_OVER_24_HOURS: 1, CALL_ALSO_IN_OTHER_FILE: 12, TIME_ZONE_ASSUMED: 1 },
  reject_reasons: { INVALID_PHONE_NUMBER: 2, INVALID_TIMESTAMP: 1, DUPLICATE_ROW: 2 },
});
const runB = addRun(files.b, {
  rows_rejected: 1, warning_count: 5, warnings: { TIME_ZONE_ASSUMED: 1, IMEI_INVALID: 4 },
  reject_reasons: { WRONG_COLUMN_COUNT: 1 },
});
export const rejects = new Map([
  [runA.id, [
    { source_row: 17, reason: "INVALID_PHONE_NUMBER", field: "called_number", duplicate_of: null },
    { source_row: 40, reason: "DUPLICATE_ROW", field: null, duplicate_of: 39 },
    { source_row: 41, reason: "INVALID_TIMESTAMP", field: "call_datetime", duplicate_of: null },
    { source_row: 77, reason: "DUPLICATE_ROW", field: null, duplicate_of: 76 },
    { source_row: 90, reason: "INVALID_PHONE_NUMBER", field: "calling_number", duplicate_of: null },
  ]],
  [runB.id, [{ source_row: 22, reason: "WRONG_COLUMN_COUNT", field: null, duplicate_of: null }]],
]);

const REFERENCE = ["record_type", "record_id", "case_id", "evidence_id", "run_id", "original_filename", "source_row", "source_place"];

/** Stores the original line and returns the reference to it. */
function keep(recordType, file, run, row, place, columns, values, fields, warnings = []) {
  const reference = {
    record_type: recordType, record_id: id(5), case_id: file.case_id, evidence_id: file.id, run_id: run.id,
    original_filename: file.original_filename, source_row: row, source_place: place,
  };
  sources.set(reference.record_id, {
    ...reference, relative_path: file.relative_path, source_sha256: file.sha256, parser_version: run.parser_version,
    is_current: true, source_columns: columns, source_values: values, fields, warnings, corrections: [],
  });
  return reference;
}
export const referenceOf = (recordId) => {
  const view = sources.get(recordId);
  return Object.fromEntries(REFERENCE.map((name) => [name, view[name]]));
};

function line(file, run, row, call, place) {
  const [cell, tower] = TOWERS[row % 3];
  const [day, time] = call.started_at.split("T");
  const [y, m, d] = day.split("-");
  const imei = "350000000000017";
  const kept = keep("CDR", file, run, row, place, CDR_COLUMNS, [
    local(call.calling_number), local(call.called_number), `${d}/${m}/${y}`, time.slice(0, 8),
    String(call.duration_seconds ?? ""), call.type, imei, cell, tower,
  ], {
    calling_number: call.calling_number, called_number: call.called_number, started_at: call.started_at,
    duration_seconds: call.duration_seconds, call_type: call.type, imei, imsi: null, cell_id: cell, tower_location: tower,
  }, row % 29 === 0 ? ["IMSI_INVALID"] : []);
  run.rows_imported += 1;
  return {
    record_id: kept.record_id, evidence_id: file.id, run_id: run.id, original_filename: file.original_filename,
    source_row: row, call_type: call.type, cell_id: cell, tower_location: tower, imei, warnings: [],
  };
}

const PARTNERS = ["102", "102", "102", "107", "102", "110", "107", "115", "102", "120", "110", "133", "107", "102"];
let rowA = 5;
let rowB = 5;
for (let n = 0; n < 120; n += 1) {
  const own = phone("101");
  const partner = phone(PARTNERS[n % PARTNERS.length]);
  const incoming = n % 3 === 1;
  const sms = n % 8 === 5;
  const day = n < 14 ? 4 : 1 + Math.floor(n / 6);
  const hour = [9, 11, 13, 16, 20, 23][n % 6];
  const call = {
    calling_number: incoming ? partner : own, called_number: incoming ? own : partner,
    started_at: `2026-03-${two(day)}T${two(hour)}:${two((n * 7) % 60)}:${two((n * 13) % 60)}+05:30`,
    duration_seconds: sms ? null : 20 + ((n * 37) % 640),
    type: sms ? (incoming ? "SMS_IN" : "SMS_OUT") : (incoming ? "VOICE_IN" : "VOICE_OUT"),
  };
  call.records = [line(files.a, runA, rowA, call, null)];
  rowA += 1;
  if (partner === phone("102") && n % 4 === 0) {
    call.records.push(line(files.b, runB, rowB, call, "Sheet1"));
    rowB += 1;
  }
  calls.push(call);
}
for (let n = 0; n < 40; n += 1) {
  const call = {
    calling_number: phone(n % 2 ? "102" : "107"), called_number: phone(n % 2 ? "107" : "102"),
    started_at: `2026-03-${two(2 + (n % 18))}T${two(8 + (n % 14))}:${two((n * 11) % 60)}:00+05:30`,
    duration_seconds: 30 + n * 9, type: "VOICE_OUT",
  };
  call.records = [line(files.b, runB, rowB, call, "Sheet1")];
  rowB += 1;
  calls.push(call);
}
calls.sort((a, b) => a.started_at.localeCompare(b.started_at));
for (const run of [runA, runB]) run.rows_read = run.rows_imported + run.rows_rejected + run.rows_duplicate;

const runIp = addRun(files.ip, { rows_read: 8, rows_imported: 8, warnings: { SOURCE_PORT_NOT_USED: 1 }, warning_count: 1 });
export const sessions = Array.from({ length: 8 }, (_unused, n) => {
  const fields = {
    subscriber: n === 7 ? null : phone(n % 2 ? "101" : "107"), private_ip: `10.0.0.${n + 4}`,
    public_ip: n % 3 ? "192.0.2.14" : "198.51.100.7", public_port: 40_000 + n, destination_ip: "203.0.113.20", destination_port: 443,
    started_at: `2026-03-0${n + 1}T1${n}:15:00+05:30`, ended_at: `2026-03-0${n + 1}T1${n}:45:10+05:30`,
    upload_bytes: 120_000 * (n + 1), download_bytes: 5_400_000 * (n + 1), imei: "350000000000017", imsi: null, cell_id: "TST-1001-1",
  };
  const source = keep("IPDR", files.ip, runIp, n + 3, null,
    ["MSISDN", "Private IP", "Public IP", "Public Port", "Dest IP", "Dest Port", "Start", "End", "Up", "Down"],
    [fields.subscriber ? local(fields.subscriber) : "", fields.private_ip, fields.public_ip, String(fields.public_port),
      fields.destination_ip, "443", fields.started_at.slice(0, 19), fields.ended_at.slice(0, 19),
      String(fields.upload_bytes), String(fields.download_bytes)], fields);
  return { ...fields, source };
});

const runCaf = addRun(files.caf, { rows_read: 2, rows_imported: 2, warnings: { WRAPPED_TEXT_JOINED: 1 }, warning_count: 1 });
export const forms = [
  ["101", "Ilango Testname", "12, Sample Street, Anna Nagar, Chennai 600040"],
  ["107", "Revathi Testname", "4, Example Road, Tambaram, Chennai 600045"],
].map(([n, name, address], index) => {
  const fields = {
    phone: phone(n), subscriber_name: name, father_or_spouse_name: "Sundaram Testname", date_of_birth: "1988-06-17", address,
    id_type: "Voter ID", id_number: `TST000000${n}`, alternate_phone: phone("150"), email: `sample${n}@example.org`,
    sim_number: null, imei: null, activated_at: "2025-08-02", operator: "Test Telecom", circle: "Tamil Nadu", point_of_sale: null,
  };
  const source = keep("CAF", files.caf, runCaf, index + 1, `page ${index + 1}`,
    ["Mobile Number", "Customer Name", "Father/Husband", "DOB", "Address", "ID Proof", "ID No", "Activation"],
    [`9000000${n}`, name, fields.father_or_spouse_name, "17-06-1988", address, "Voter ID", fields.id_number, "02-08-2025"], fields);
  return { ...fields, source };
});

const runBank = addRun(files.bank, { rows_read: 9, rows_imported: 9 });
let balance = 25_000_000;
export const payments = [
  ["2026-03-01T00:00:00+05:30", false, "Salary synthetic", null, 4_500_000, "NEFT", "Example Works"],
  ["2026-03-04T10:42:10+05:30", true, "UPI/9000000107/transfer", 9_950_000, null, "UPI", "Revathi Testname"],
  ["2026-03-04T10:51:44+05:30", true, "UPI/9000000107/transfer", 5_000_000, null, "UPI", "Revathi Testname"],
  ["2026-03-04T11:20:05+05:30", true, "IMPS refund", null, 10_000_000, "IMPS", "Example Traders"],
  ["2026-03-04T11:42:30+05:30", true, "IMPS/000555666777", 9_000_000, null, "IMPS", null],
  ["2026-03-06T00:00:00+05:30", false, "ATM withdrawal test branch", 1_000_000, null, "ATM", null],
  ["2026-03-09T18:05:00+05:30", true, "UPI/shop@example", 45_050, null, "UPI", "Sample Stores"],
  ["2026-03-12T09:00:00+05:30", true, "UPI/9000000110/rent", 2_000_000, null, "UPI", "Example Tenant"],
  ["2026-03-15T00:00:00+05:30", false, "Interest", null, 12_345, "INT", null],
].map(([at, hasTime, description, debit, credit, channel, name], n) => {
  balance += (credit ?? 0) - (debit ?? 0);
  const fields = {
    account_number: "000111222333", holder_name: "Ilango Testname", transaction_at: at, has_time: hasTime, value_date: at.slice(0, 10),
    description, reference: `TST${1000 + n}`, counterparty_account: description.includes("000555666777") ? "000555666777" : null,
    counterparty_name: name, debit_paise: debit, credit_paise: credit, balance_paise: balance, channel,
  };
  const rupees = (paise) => (paise === null ? "" : (paise / 100).toFixed(2));
  const source = keep("BANK_STATEMENT", files.bank, runBank, n + 8, "Statement",
    ["Txn Date", "Description", "Ref No", "Debit", "Credit", "Balance", ""],
    [hasTime ? at.slice(0, 19).replace("T", " ") : at.slice(0, 10), description, fields.reference,
      rupees(debit), rupees(credit), rupees(balance), ""], fields);
  return { ...fields, source };
});

// ----- the other case --------------------------------------------------------------

const otherRun = addRun(otherCdr, { rows_read: 1 });
const otherBankRun = addRun(otherBank, { rows_read: 1, rows_imported: 1 });
const foreignLine = line(otherCdr, otherRun, 9, {
  calling_number: phone("140"), called_number: phone("107"), started_at: "2026-02-10T15:00:00+05:30", duration_seconds: 65, type: "VOICE_OUT",
}, null);
const foreignCall = referenceOf(foreignLine.record_id);
const foreignPayment = keep("BANK_STATEMENT", otherBank, otherBankRun, 14, null, ["Account", "Amount"], ["000555666777", "90000.00"],
  { account_number: "000555666777", debit_paise: null, credit_paise: 9_000_000, has_time: false });

const firstLine = (call) => referenceOf(call.records[0].record_id);
export const otherCasesOf = (number) =>
  (number === phone("107") ? [{ case_id: other.id, crime_number: other.crime_number, source: foreignCall }] : []);
export const links = [
  {
    entity_type: "PHONE", value: phone("107"), source: firstLine(calls.find((one) => one.called_number === phone("107"))),
    other_cases: otherCasesOf(phone("107")),
  },
  {
    entity_type: "BANK_ACCOUNT", value: "000555666777", source: payments[4].source,
    other_cases: [{ case_id: other.id, crime_number: other.crime_number, source: foreignPayment }],
  },
];

// ----- leads and next steps ------------------------------------------------------

const own = calls.filter((one) => [one.calling_number, one.called_number].includes(phone("101")));
const night = own.filter((one) => one.started_at.slice(11, 13) === "23");
const with102 = calls.filter((one) => [one.calling_number, one.called_number].includes(phone("102")));
const shared = sessions.filter((one) => one.public_ip === "192.0.2.14");
export const leads = [
  {
    type: "NIGHT_ACTIVITY", subject: phone("101"), facts: { calls: own.length, night_calls: night.length, nights: 19 },
    text_en: `${phone("101")} has ${night.length} of ${own.length} calls between 23:00 and 05:00.`,
    text_ta: `${phone("101")}: மொத்தம் ${own.length} அழைப்புகளில் ${night.length} அழைப்புகள் 23:00 முதல் 05:00 வரை.`,
    records: night.slice(0, 10).map(firstLine), record_count: night.length,
  },
  {
    type: "RAPID_CREDIT_DEBIT", subject: "000111222333",
    facts: { credit_paise: 10_000_000, debit_paise: 9_000_000, minutes: 60, debits: 1, at: payments[3].transaction_at, same_day_only: false },
    text_en: "Account 000111222333 received Rs 1,00,000.00 on 2026-03-04 11:20:05 IST, and Rs 90,000.00 left it within 60 minutes in 1 payments.",
    text_ta: "கணக்கு 000111222333: 2026-03-04 11:20:05 IST அன்று Rs 1,00,000.00 வரவு, அதன் பின் 60 நிமிடங்களுக்குள் 1 பரிவர்த்தனைகளில் Rs 90,000.00 பற்று.",
    records: [payments[3].source, payments[4].source], record_count: 2,
  },
  {
    type: "SHARED_IP", subject: "192.0.2.14", facts: { subscribers: [phone("101"), phone("107")], sessions: shared.length },
    text_en: `2 numbers used the public IP address 192.0.2.14, in ${shared.length} sessions.`,
    text_ta: `192.0.2.14 என்ற பொது IP முகவரியை 2 எண்கள் ${shared.length} அமர்வுகளில் பயன்படுத்தின.`,
    records: shared.map((one) => one.source), record_count: shared.length,
  },
];
export const steps = [
  {
    code: "REQUEST_SUBSCRIBER_DETAILS", subject: phone("102"), template: "LETTER_TELECOM",
    records: with102.slice(0, 5).map(firstLine), evidence_ids: [files.a.id],
    text_en: `Request the subscriber details (CAF) of ${phone("102")}: it takes part in ${with102.length} calls, and no form for it is imported.`,
    text_ta: `${phone("102")} எண்ணின் சந்தாதாரர் விவரங்களை (CAF) கோரவும்: இது ${with102.length} அழைப்புகளில் உள்ளது, ஆனால் அதன் படிவம் இறக்குமதி செய்யப்படவில்லை.`,
  },
  {
    code: "TRACE_RECIPIENT_ACCOUNT", subject: "000555666777", template: "LETTER_BANK", records: [payments[4].source], evidence_ids: [files.bank.id],
    text_en: "Request the statement of account 000555666777: it received Rs 90,000.00 in 1 payments.",
    text_ta: "கணக்கு 000555666777 இன் அறிக்கையைக் கோரவும்: இது 1 பரிவர்த்தனைகளில் Rs 90,000.00 பெற்றுள்ளது.",
  },
  {
    code: "IDENTIFY_IP_USER", subject: "192.0.2.14", template: "LETTER_TELECOM", records: [sessions[7].source], evidence_ids: [files.ip.id],
    text_en: "Ask the operator who used the public IP address 192.0.2.14: it stands in 1 sessions without a subscriber.",
    text_ta: "192.0.2.14 என்ற பொது IP முகவரியைப் பயன்படுத்தியவர் யார் என ஆபரேட்டரிடம் கேட்கவும்: சந்தாதாரர் விவரமின்றி 1 அமர்வுகளில் உள்ளது.",
  },
  {
    code: "VERIFY_ADDRESS", subject: phone("101"), template: null, records: [forms[0].source], evidence_ids: [files.caf.id],
    text_en: `Verify on site the address in the subscriber form of ${phone("101")}.`,
    text_ta: `${phone("101")} எண்ணின் சந்தாதாரர் படிவத்தில் உள்ள முகவரியை நேரில் சரிபார்க்கவும்.`,
  },
  {
    code: "IMPORT_FILE", subject: toCheck.original_filename, template: null, records: [], evidence_ids: [toCheck.id],
    text_en: `Import ${toCheck.original_filename}: the file is in the evidence folder but its records are not searched yet.`,
    text_ta: `${toCheck.original_filename} கோப்பை இறக்குமதி செய்யவும்: அதன் பதிவுகள் இன்னும் தேடப்படவில்லை.`,
  },
  {
    code: "COMPARE_WITH_CASE", subject: phone("107"), template: null, records: [links[0].source, foreignCall], evidence_ids: [files.a.id],
    text_en: `Compare with case ${other.crime_number}: ${phone("107")} stands in both cases.`,
    text_ta: `வழக்கு ${other.crime_number} உடன் ஒப்பிடவும்: ${phone("107")} இரண்டு வழக்குகளிலும் உள்ளது.`,
  },
];

export const mainCase = main;
export const currentFiles = files;
