/** What the backend sends and accepts. Mirrors docs/api/openapi-current.json. */

export type Uuid = string;
/** ISO 8601 with offset. */
export type Moment = string;
/** YYYY-MM-DD */
export type Day = string;

// ----- session and users ---------------------------------------------------

export type Role = "IO" | "ADMIN";

export interface SessionState {
  user_id: Uuid;
  username: string;
  display_name: string;
  role: string;
  locked: boolean;
  must_change_password: boolean;
  idle_lock_minutes: number;
  idle_seconds_left: number;
}

export interface UserView {
  id: Uuid;
  username: string;
  display_name: string;
  role: string;
  is_active: boolean;
  created_at: Moment;
}

export interface Colleague {
  id: Uuid;
  display_name: string;
  username: string;
}

// ----- cases ---------------------------------------------------------------

export interface Case {
  id: Uuid;
  owner_id: Uuid;
  crime_number: string;
  incident_date: Day;
  station: string;
  district: string;
  description: string;
  status: string;
  evidence_folder: string | null;
  created_at: Moment;
  updated_at: Moment;
  last_activity_at: Moment;
}

/** Only the owner may correct these. The crime number stays. */
export type CaseChange = Partial<Omit<NewCase, "crime_number">>;

export interface NewCase {
  crime_number: string;
  incident_date: Day;
  station: string;
  district: string;
  description: string;
}

export interface Assignment {
  user_id: Uuid;
  display_name: string;
  assigned_at: Moment;
}

export interface HistoryEntry {
  seq: number;
  occurred_at: Moment;
  actor_name: string | null;
  action: string;
  outcome: string;
  target_type: string | null;
}

export interface Overview {
  cases: number;
  open_cases: number;
  evidence_files: number;
  waiting_files: number;
  failed_files: number;
  to_do: { case_id: Uuid; crime_number: string; waiting: number; unread: number; failed: number }[];
  recent: (HistoryEntry & { case_id: Uuid; crime_number: string })[];
}

export interface SystemStatus {
  app_version: string;
  database: { state: string; version: string; schema_version: number };
  storage: { data_free_bytes: number; database_bytes: number };
  disk_encryption: "ON" | "OFF" | "UNKNOWN";
  ocr: { engine: string; min_confidence: number };
}

// ----- running work -----------------------------------------------------------

export type Work = "SCAN" | "IMPORT" | "OCR" | "QUESTION" | "DOCUMENT";

/** What the engine really does right now. ``total`` null: unknown, so no percentage. */
export interface Activity {
  id: Uuid;
  work: Work;
  step: string;
  target_id: Uuid | null;
  done: number;
  total: number | null;
  seconds: number;
}

// ----- text recognition ---------------------------------------------------------

export interface OcrPiece {
  line: number;
  left: number;
  right: number;
  text: string;
  confidence: number;
  corrected: boolean;
  /** What the machine read, if an officer corrected it. */
  read_as: string | null;
}

export interface OcrPage {
  page: number;
  status: "READ" | "FAILED";
  confidence: number | null;
  threshold: number;
  needs_review: boolean;
  reviewed_at: Moment | null;
  reviewed_by_name: string | null;
  doubtful: number;
  pieces: OcrPiece[];
}

export interface OcrView {
  engine: string;
  page_count: number | null;
  pages: OcrPage[];
  /** Every page is read, and the officer has looked at each doubtful one. */
  finished: boolean;
  editable: boolean;
}

// ----- evidence and imports --------------------------------------------------

export interface Evidence {
  id: Uuid;
  case_id: Uuid;
  original_filename: string;
  relative_path: string;
  file_format: string;
  size_bytes: number;
  sha256: string;
  file_type: string;
  category: string | null;
  source_modified_at: Moment | null;
  provenance_note: string | null;
  ingested_at: Moment;
  ingested_by: Uuid;
  processing_status: string;
  status_reason: string | null;
}

export interface ScanResult {
  new: number;
  unchanged: number;
  changed: string[];
  missing: string[];
  unreadable: { relative_path: string; reason: string }[];
}

export interface RejectedLine {
  source_row: number;
  reason: string;
  field: string | null;
  duplicate_of: number | null;
}

export interface ImportSummary {
  id: Uuid;
  case_id: Uuid;
  evidence_id: Uuid;
  original_filename: string;
  relative_path: string;
  source_sha256: string;
  /** CDR, IPDR, CAF or BANK_STATEMENT */
  record_type: string;
  parser_version: string;
  imported_by: Uuid;
  started_at: Moment;
  finished_at: Moment;
  status: string;
  failure_code: string | null;
  failure_fields: string[];
  header_row: number | null;
  rows_read: number;
  rows_imported: number;
  rows_rejected: number;
  rows_duplicate: number;
  warning_count: number;
  warnings: Record<string, number>;
  reject_reasons: Record<string, number>;
  sample_rejects: RejectedLine[];
  superseded_by: Uuid | null;
}

// ----- searches --------------------------------------------------------------

export type Direction = "INCOMING" | "OUTGOING" | "SELF";
export type Kind = "VOICE" | "SMS" | "UNKNOWN";
export type Tool =
  | "NUMBER_SUMMARY" | "CONTACTS" | "CALLS" | "DAYS"
  | "SHARED_NUMBERS" | "IMPORT_QUALITY" | "RECORD_SOURCES";

export interface CallFilter {
  start?: Moment | null;
  end?: Moment | null;
  number?: string | null;
  contact?: string | null;
  direction?: Direction | null;
  kind?: Kind | null;
  daily_from?: string | null;
  daily_to?: string | null;
  evidence_id?: Uuid | null;
}

export interface Limitation {
  code: string;
  text: string;
  count?: number | null;
  evidence_ids?: Uuid[];
}

export interface EvidenceSource {
  evidence_id: Uuid;
  run_id: Uuid;
  original_filename: string;
  relative_path: string;
  source_sha256: string;
  records: number | null;
}

export interface Searched {
  files: number;
  first_call_at: Moment | null;
  last_call_at: Moment | null;
}

export interface QueryResult<T> {
  query: Tool;
  description: string;
  case_id: Uuid;
  filter: CallFilter | null;
  basis?: string;
  result_count: number;
  call_count: number | null;
  record_count: number | null;
  limit: number | null;
  offset: number;
  has_more: boolean;
  results: T[];
  evidence_sources: EvidenceSource[];
  searched: Searched;
  limitations: Limitation[];
}

export interface RecordReference {
  record_id: Uuid;
  evidence_id: Uuid;
  run_id: Uuid;
  original_filename: string;
  source_row: number;
  call_type: string | null;
  cell_id: string | null;
  tower_location: string | null;
  imei: string | null;
  warnings: string[];
}

export interface Call {
  calling_number: string;
  called_number: string;
  started_at: Moment;
  duration_seconds: number | null;
  kind: Kind;
  direction: Direction | null;
  record_count: number;
  records: RecordReference[];
}

export interface NumberSummary {
  calls: number;
  incoming: number;
  outgoing: number;
  self_calls: number;
  voice: number;
  sms: number;
  unknown_kind: number;
  total_duration_seconds: number;
  contacts: number;
  active_days: number;
  first_call: Call | null;
  last_call: Call | null;
}

export interface Contact {
  contact: string;
  calls: number;
  incoming: number;
  outgoing: number;
  self_calls: number;
  total_duration_seconds: number;
  first_at: Moment;
  last_at: Moment;
  supporting_filter?: CallFilter | null;
}

export interface DayCount {
  day: Day;
  calls: number;
  incoming: number | null;
  outgoing: number | null;
  self_calls: number | null;
  total_duration_seconds: number;
  first_at: Moment;
  last_at: Moment;
  supporting_filter?: CallFilter | null;
}

export interface NumberInFile {
  evidence_id: Uuid;
  run_id: Uuid;
  original_filename: string;
  records: number;
  first_source_row: number;
  first_at: Moment;
  last_at: Moment;
  supporting_filter?: CallFilter | null;
}

export interface SharedNumber {
  number: string;
  file_count: number;
  records: number;
  files: NumberInFile[];
}

export interface ImportQuality {
  files_in_use: number;
  files_replaced: number;
  failed_attempts: number;
  files_waiting: number;
  rows_read: number;
  rows_imported: number;
  rows_rejected: number;
  rows_duplicate: number;
  reject_reasons: Record<string, number>;
  warnings: Record<string, number>;
}

// ----- assistant ---------------------------------------------------------------

export interface Reason {
  code: string;
  text: string;
}

export interface ModelInfo {
  id: string;
  display_name: string;
  name: string;
  digest: string;
  prompt_version: string;
  config_version: string;
  evaluated: boolean;
}

export interface ModelChoice {
  id: string;
  display_name: string;
  /** The exact name of the package in Ollama. */
  tag: string;
  installed: boolean;
  selected: boolean;
  evaluated: boolean;
}

export interface AssistantStatus {
  state: string;
  model: ModelInfo | null;
  models: ModelChoice[];
}

export interface Understood {
  tool: Tool;
  number?: string | null;
  contact?: string | null;
  first_day?: Day | null;
  last_day?: Day | null;
  daily_from?: string | null;
  daily_to?: string | null;
  direction?: Direction | null;
  kind?: Kind | null;
  /** Parts that only the model read: number, contact, days, hours, direction, kind. */
  unchecked?: string[];
  /** Parts kept from the previous question. */
  carried?: string[];
}

export interface SourceLine {
  reference: string;
  label: string;
  evidence_id: Uuid;
  run_id: Uuid;
  record_id: Uuid;
  original_filename: string;
  evidence_sha256: string;
  source_row: number;
  is_current: boolean;
}

export interface CheckedCitation {
  is_valid: boolean;
  problems: Reason[];
  source: SourceLine | null;
}

export type ClaimStatus =
  | "VERIFIED" | "NOT_VERIFIABLE" | "PARTIALLY_SUPPORTED" | "UNSUPPORTED" | "INVALID_CITATION";

export interface CheckedClaim {
  kind: "OBSERVED_FACT" | "CALCULATED_SUMMARY" | "HYPOTHESIS" | "INVESTIGATOR_CONCLUSION";
  status: ClaimStatus;
  text: string;
  statement: string | null;
  statement_ta?: string | null;
  explanation: Reason[];
  citations: CheckedCitation[];
  measure?: string | null;
  measure_ta?: string | null;
  calculated_value?: number | string | null;
  supporting_filter?: CallFilter | null;
}

export interface GroundedAnswer {
  case_id: Uuid;
  origin: "AI" | "INVESTIGATOR";
  outcome: "ANSWERED" | "PARTLY_ANSWERED" | "REFUSED";
  refusal: Reason | null;
  summary: string[];
  claims: CheckedClaim[];
  status_counts: Record<string, number>;
  missing_evidence: Limitation[];
  limitations: Limitation[];
  queries: {
    query: Tool;
    filter: CallFilter | null;
    result_count: number;
    call_count: number | null;
    record_count: number | null;
    searched: Searched;
    evidence_sources: EvidenceSource[];
  }[];
}

export type AssistantOutcome =
  | "ANSWERED" | "PARTLY_ANSWERED" | "REFUSED" | "NEEDS_INPUT" | "NOT_UNDERSTOOD" | "OPENS_VIEW";

/** A screen that answers the question better than a search of the calls. */
export type OpensView =
  | "NEXT_STEPS" | "SUMMARY" | "LEGAL" | "DOCUMENTS" | "LEADS" | "LINKS" | "TIMELINE" | "PAYMENTS"
  | "NUMBER";

export interface RecordLine {
  text_en: string;
  text_ta: string;
  sources: Reference[];
  source_count: number;
  other_cases: Uuid[];
}

/** From statements, internet sessions, subscriber forms or the whole case. */
export interface RecordAnswer {
  topic: string;
  searched_en: string;
  searched_ta: string;
  number: string | null;
  account: string | null;
  side: "DEBIT" | "CREDIT" | null;
  min_paise: number | null;
  first_day: string | null;
  last_day: string | null;
  lines: RecordLine[];
  total: number;
  advisory_en: string | null;
  advisory_ta: string | null;
  /** Another officer asked, or access has ended: lines about other cases are not shown. */
  for_asker: boolean;
}

/** What a request for a letter already says. */
export interface DocumentRequest {
  template: string | null;
  language: "en" | "ta";
  fields: Record<string, string>;
}

export interface AssistantAnswer {
  question_id: Uuid;
  case_id: Uuid;
  outcome: AssistantOutcome;
  understood: Understood | null;
  answer: GroundedAnswer | null;
  result: QueryResult<unknown> | null;
  refusal: Reason | null;
  notices: Reason[];
  opens?: OpensView | null;
  records?: RecordAnswer | null;
  document?: DocumentRequest | null;
  ocr_confidence?: number | null;
  model: ModelInfo;
  timing_ms: Record<string, number>;
}

// ----- conversations ----------------------------------------------------

export interface Conversation {
  id: Uuid;
  title: string;
  created_at: Moment;
  last_message_at: Moment | null;
  message_count: number;
  archived_at: Moment | null;
}

export interface Message {
  id: Uuid;
  position: number;
  question: string;
  asked_at: Moment;
  asked_by_name: string;
  language: "en" | "ta";
  response: AssistantAnswer;
  evidence_replaced: boolean;
}

export type Rating = "HELPFUL" | "INCORRECT" | "INCOMPLETE" | "NEEDS_REVIEW";

// ----- analysis ---------------------------------------------------------------------

export type RecordType = "CDR" | "IPDR" | "CAF" | "BANK_STATEMENT" | "OTHER";

/** One line of one evidence file, of this case or of another case of the officer. */
export interface Reference {
  record_type: RecordType;
  record_id: Uuid;
  /** Read the line under this case, which can be another one. */
  case_id: Uuid;
  evidence_id: Uuid;
  run_id: Uuid;
  original_filename: string;
  source_row: number;
  /** Sheet or page. */
  source_place: string | null;
  /** Percent, if the line was read from a scan. */
  ocr_confidence?: number | null;
}

/** A record beside the original line it came from. */
export interface SourceLineView extends Reference {
  relative_path: string;
  source_sha256: string;
  parser_version: string;
  is_current: boolean;
  source_columns: string[];
  source_values: string[];
  fields: Record<string, unknown>;
  warnings: string[];
  corrections: { read_as: string; text: string; by_name: string; at: Moment }[];
}

export interface LinkedCase {
  case_id: Uuid;
  crime_number: string;
  source: Reference;
}

/** A value of this case that also stands in another case of the officer. */
export interface CaseMatch {
  entity_type: string;
  value: string;
  source: Reference;
  other_cases: LinkedCase[];
}

export interface Subscriber {
  subscriber_name: string | null;
  father_or_spouse_name: string | null;
  date_of_birth: Day | null;
  address: string | null;
  id_type: string | null;
  id_number: string | null;
  alternate_phone: string | null;
  email: string | null;
  sim_number: string | null;
  imei: string | null;
  activated_at: Day | null;
  operator: string | null;
  circle: string | null;
  source: Reference;
}

export interface Payment {
  account_number: string | null;
  holder_name: string | null;
  transaction_at: Moment;
  /** False if the file gives only a date. */
  has_time: boolean;
  description: string | null;
  reference: string | null;
  counterparty_account: string | null;
  counterparty_name: string | null;
  debit_paise: number | null;
  credit_paise: number | null;
  balance_paise: number | null;
  channel: string | null;
  source: Reference;
}

export interface Payments {
  results: Payment[];
  total: number;
  debit_paise: number;
  credit_paise: number;
  limitations: Limitation[];
}

export interface Profile {
  number: string;
  calls: {
    calls: number;
    incoming: number;
    outgoing: number;
    sms: number;
    total_duration_seconds: number;
    first_at: Moment | null;
    last_at: Moment | null;
    active_days: number;
    unique_contacts: number;
    repeat_contacts: number;
    top_contacts: { contact: string; calls: number }[];
  };
  subscribers: Subscriber[];
  sessions: {
    sessions: number;
    first_at: Moment | null;
    last_at: Moment | null;
    upload_bytes: number;
    download_bytes: number;
    public_ips: string[];
  };
  payments: Payment[];
  payment_count: number;
  other_cases: LinkedCase[];
  limitations: Limitation[];
}

export type EventKind = "CALL" | "SMS" | "SESSION" | "PAYMENT";

export interface TimelineEvent {
  at: Moment;
  kind: EventKind;
  has_time: boolean;
  details: Record<string, unknown>;
  source: Reference;
}

export interface DayEvents {
  day: Day;
  kind: EventKind;
  count: number;
}

export interface Timeline {
  events: TimelineEvent[];
  total: number;
  /** Everything that fits the filters, not only this page. */
  by_day: DayEvents[];
  limitations: Limitation[];
}

export type LeadType =
  | "NIGHT_ACTIVITY" | "ACTIVITY_SPIKE" | "CALL_FORWARDING" | "RAPID_CREDIT_DEBIT"
  | "ROUND_AMOUNTS" | "CALL_NEAR_PAYMENT" | "SHARED_IP";

export interface Rules {
  night_from: string;
  night_to: string;
  min_night_calls: number;
  spike_factor: number;
  min_spike_calls: number;
  forward_seconds: number;
  min_forwarded: number;
  rapid_minutes: number;
  rapid_percent: number;
  min_rapid_rupees: number;
  round_rupees: number;
  min_round_rupees: number;
  near_minutes: number;
}

export interface Lead {
  type: LeadType;
  subject: string;
  facts: Record<string, unknown>;
  text_en: string;
  text_ta: string;
  records: Reference[];
  record_count: number;
}

export interface Leads {
  leads: Lead[];
  rules: Rules;
  limitations: Limitation[];
}

/** A suggestion with the finding behind it. */
export interface Step {
  code: string;
  subject: string;
  text_en: string;
  text_ta: string;
  template: string | null;
  records: Reference[];
  evidence_ids: Uuid[];
}

export interface CaseSummary {
  files: {
    evidence_id: Uuid;
    original_filename: string;
    sha256: string;
    category: string | null;
    processing_status: string;
    rows_imported: number;
    rows_rejected: number;
  }[];
  first_at: Moment | null;
  last_at: Moment | null;
  counts: Record<string, number>;
  leads: Lead[];
  links: CaseMatch[];
  next_steps: Step[];
  limitations: Limitation[];
}

export interface LegalAnswer {
  advisory_en: string;
  advisory_ta: string;
  suggestions: {
    act: string;
    section: string;
    heading: string;
    summary: string;
    /** By the Legal Cell. */
    reviewed: boolean;
    facts: { text_en: string; text_ta: string; records: Reference[] }[];
  }[];
}

// ----- documents --------------------------------------------------------------------

export type DocumentKind = "REPORT" | "LETTER" | "EMAIL";

export interface DocumentTemplate {
  /** Of a built-in template, or the id of a supplied one. */
  key: string;
  supplied: boolean;
  kind: DocumentKind;
  name_en: string;
  name_ta: string;
  /** ``suggestion`` was found in the case. The officer checks and may change it. */
  fields: { key: string; label_en: string; label_ta: string; multiline: boolean; suggestion?: string | null }[];
}

export interface CaseDocument {
  id: Uuid;
  name: string;
  kind: DocumentKind;
  template: string;
  language: "en" | "ta";
  version: number;
  status: "DRAFT" | "REVIEWED";
  created_at: Moment;
  created_by_name: string;
  reviewed_at: Moment | null;
  reviewed_by_name: string | null;
  files: { file_format: "docx" | "pdf" | "txt"; filename: string; sha256: string; size_bytes: number }[];
  fields: Record<string, string>;
}

export interface DocumentPreview {
  text: string;
  /** Per format: whether the file still has the recorded SHA-256. */
  intact: Record<string, boolean>;
}

// ----- administration ------------------------------------------------------------------

export interface AuditEvent {
  seq: number;
  occurred_at: Moment;
  actor_name: string | null;
  computer_name: string;
  action: string;
  outcome: string;
  case_id: Uuid | null;
  target_type: string | null;
  target_id: Uuid | null;
  metadata: Record<string, unknown>;
}

export interface AuditPage {
  events: AuditEvent[];
  total: number;
  /** All actions that occur, for the filter. */
  actions: string[];
}

export interface AuditCheck {
  intact: boolean;
  checked: number;
  first_problem: number | null;
}

export interface AuditExport {
  path: string;
  sha256: string;
  events: number;
  intact: boolean;
}

export interface AnonymisedExport {
  path: string;
  sha256: string;
  records: Record<string, number>;
  /** A few records to look at before the file is given to anyone. */
  sample: Record<string, unknown>[];
}
