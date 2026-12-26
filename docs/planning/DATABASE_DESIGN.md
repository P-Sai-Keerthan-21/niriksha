# DATABASE_DESIGN

**Built so far: sections 11 (T6), 12 (T7), 13 (T8) and 14 (CDR import), which take precedence over the drafts in sections 1 to 9 where they differ.** PostgreSQL (FR-14.1). Draft schema; names and types are proposals. All timestamps timestamptz. All case-scoped tables carry case_id.

## 1. Entity relationships

```
users 1--n cases 1--1 case_folders
cases 1--n evidence_files 1--n {cdr_records | ipdr_records | caf_records | bank_transactions | ocr_extracts}
cases 1--n import_runs 1--n import_rejects
cases 1--n chat_messages ; cases 1--n chat_summaries
cases 1--n documents 1--n document_versions ; templates 1--n documents
entities 1--n entity_occurrences (-> case, file, row/page)
cases 1--n findings
users 1--n audit_log (hash-chained) ; model_registry 1--n audit_log(model_id)
jobs 1--n job_items
```

## 2. Tables (key columns)

| Table | Key columns | Notes |
|---|---|---|
| users | id, username UNIQUE, password_hash, role CHECK IN (IO, ADMIN), active, created_at | FR-1.x |
| sessions | id, user_id, token_hash, last_activity_at, locked | idle lock |
| settings | key, value | thresholds, language |
| cases | id, owner_id, crime_number, incident_date, station, district, description, status, created_at, last_activity_at | FR-2.1, 2.3; unique rule pending OQ-7 |
| case_folders | case_id UNIQUE, folder_path | 1:1, FR-2.2 |
| evidence_files | id, case_id, rel_path, file_name, size_bytes, sha256, detected_type, record_type, record_type_overridden, status, first_read_at | FR-3, FR-4.1; UNIQUE(case_id, rel_path, sha256) |
| jobs / job_items | id, case_id, kind, state; item: file_id/page, state, error, attempts | NFR-REL resume |
| import_runs | id, case_id, file_id, rows_read, rows_accepted, rows_rejected, warnings | FR-5.6; CHECK read = accepted + rejected |
| import_rejects | run_id, source_row_or_page, reason, raw_excerpt | never silent discard |
| cdr_records | id, case_id, file_id, source_row, a_number, b_number, start_ts, duration_s, call_type, imei, imsi, cell_id, tower_location, raw jsonb | FR-5.1 |
| ipdr_records | id, case_id, file_id, source_row, src_ip, dst_ip, src_port, dst_port, start_ts, end_ts, bytes, public_ip, nat_info, raw jsonb | FR-5.2 |
| caf_records | id, case_id, file_id, source_row_or_page, name, relation_name, dob, address, id_type, id_number, sim_iccid, imei, activation_date, operator, circle | FR-5.3 |
| bank_transactions | id, case_id, file_id, source_row_or_page, account_ref, txn_date, txn_time (nullable), narration, debit, credit, balance, mode, counterparty, upi_ref | FR-5.4. FR-8.3 matches calls within a time window, which needs txn_time; many statements give only a date, and those rows must not be matched as if the time were known |
| ocr_extracts | id, case_id, file_id, page, text, confidence, reviewed | FR-6.x, label "processed extract (OCR)" |
| entities | id, owner_id, type (PHONE, IMEI, ACCOUNT, NAME, IP), normalized_value | UNIQUE(owner_id, type, normalized_value) |
| entity_occurrences | entity_id, case_id, file_id, table_name, row_id, role | FR-2.4 citations |
| findings | id, case_id, kind, params jsonb, citation_ids, created_at | indicator wording only (FR-8.6) |
| chat_messages | id, case_id, role, content, language, tool_trace jsonb, model_id, created_at | FR-11.1 |
| chat_summaries | id, case_id, covers_up_to_message_id, summary | FR-11.2 |
| legal_reference | id, act, section, title, text, source_ref, version | bundled, curated (OQ-9) |
| templates | id, owner_id, name, kind, file_blob/path, sha256 | FR-12.2 |
| documents / document_versions | document: id, case_id, kind; version: version_no, path, sha256, author_id, created_at, model_id | FR-4.4, 12.6 immutable |
| model_registry | id, name, version, licence, base_model, files_sha256 jsonb, installed_by, installed_at | FR-15.2, 15.9 |
| audit_log | id bigserial, ts, user_id, username, computer_name, action, case_id, file_ref, model_id, details jsonb, prev_hash, entry_hash | FR-13.x |

## 3. Citation identity

A citation is a stable string: `case:{case_id}/file:{file_id}/{table}:{row_id}` plus a human form "Case 123/CDR_Airtel.xlsx, row 4812". Every parsed row stores source_row (or page) so the human form can be rebuilt (FR-5.5, 7.3).

## 4. Indexing strategy

- cdr_records: (case_id, a_number, start_ts), (case_id, b_number), (case_id, imei), (case_id, start_ts).
- bank_transactions: (case_id, txn_date), (case_id, upi_ref), (case_id, counterparty).
- ipdr_records: (case_id, src_ip), (case_id, dst_ip), (case_id, start_ts).
- entities UNIQUE as above; entity_occurrences (entity_id), (case_id).
- chat_messages (case_id, created_at); evidence_files (case_id, sha256).
- Name search: trigram index if the pg_trgm extension is available in the bundled build (verify).
- Load pattern for 100k+ rows: bulk COPY into the table, then ANALYZE; create secondary indexes before or after load based on measurement.

## 5. Case isolation (FR-11.3, FR-2.4)

- Application: every query takes case_id and checks cases.owner_id = current user.
- Defence in depth: row-level security on case-scoped tables using a per-request session variable (app.user_id). Cross-case entity queries join only through entities.owner_id = current user.
- Test: a second IO's cases never appear in any result.

## 6. Audit log protection (FR-13.2)

- The application connects as `tnpg_app`, which has INSERT and SELECT only on audit_log. This is the default for every new table (section 10), so no REVOKE is needed.
- BEFORE UPDATE/DELETE trigger raises an exception as a second barrier.
- entry_hash = SHA-256(prev_hash + canonical row); chain verifiable by the Admin viewer.
- Limit: a person with OS-level access and PostgreSQL superuser rights could still alter data. FR-13.2 is about changes "through the application"; the hash chain gives tamper evidence, not prevention. We state this plainly.

## 7. Encryption at rest (NFR-SEC)

PostgreSQL has no built-in transparent data encryption that I can confirm (verify). Plan: require volume encryption (e.g. BitLocker) as an installation prerequisite and document it; optionally encrypt selected sensitive columns (chat content, CAF identity fields) at application level with a key protected by the OS. Final choice depends on OQ-13.

## 8. Migrations
Versioned SQL migrations with a schema_version table, applied by a separate owner-only command before the sidecar starts, never inside the sidecar, which has no owner credential. Plain SQL files (section 11). No destructive migration without a backup prompt.

## 9. Enhancement addendum 2026-12-22 (approved with Architecture v1.0)

Additive only; no existing table is changed in meaning.

| Object | Purpose | ENH |
|---|---|---|
| `entity` | Normalised number, account, IP, IMEI or name per case | ENH-004 |
| `entity_link` | Edge with type and basis; links to the evidence rows that justify it | ENH-004 |
| `timeline_event` (view) | Unified chronological events from CDR, IPDR, bank and CAF tables; original timezone kept beside normalised time | ENH-005 |
| `indicator_finding` | Rule id, parameters, evidence row ids, status "for officer verification" | ENH-006 |
| `analysis_run` | Tool, parameters, input file hashes, output hash, code version, model id, user, time; insert-only (D-ENH-3, team-intended); replay is ENH-010 | ENH-007 (P1) |
| provenance columns | Link each chat answer and generated document to its source file hashes, the audit-log ids of its tool calls, model id and verifier result (P0). When ENH-007 lands, a nullable `analysis_run_id` link is added (additive) | ENH-002 (P0), link added by ENH-007 |

Case isolation (row-level security) and encryption choices apply to all new objects. Exact columns are fixed at build time.

## 10. Database, roles and permissions as built (T5, 2026-12-22)

| Item | Value |
|---|---|
| Application database | `tn_investigation`, UTF-8, built-in C.UTF-8 locale |
| Schema | `app`, owned by `tnpg_owner` |
| `tnpg_owner` | Superuser. Migrations and administration only, through `app.db.admin` |
| `tnpg_app` | Restricted role used by the API. Default on new tables: SELECT and INSERT |

A migration that creates a table whose rows may change must grant `UPDATE` or `DELETE` on it, limited to the columns concerned where possible.

## 11. Core investigation schema as built (T6, 2026-12-22)

Source: `backend/migrations/0001_core_investigation_schema.sql`. Identity, cases, evidence metadata, entities, findings and audit are implemented as tables and a backend service layer. Login followed in T7 (section 12), case and evidence routes in T8 (section 13). CDR import followed in section 14. Other parsers, chat, documents and the model registry are not built; their tables stay drafts above.

### ER diagram

```mermaid
erDiagram
    users ||--o{ cases : owns
    users ||--o{ case_assignments : "is assigned by"
    cases ||--o{ case_assignments : has
    cases ||--o{ evidence : contains
    evidence ||--o{ entity_occurrences : "is source of"
    entities ||--o{ entity_occurrences : "is seen as"
    cases ||--o{ findings : has
    findings ||--o{ finding_sources : "is supported by"
    evidence ||--o{ finding_sources : supports
    findings |o--o{ findings : supersedes
    users |o--o{ audit_events : performs
    cases |o--o{ audit_events : concerns

    users {
        uuid id PK
        text username UK
        text display_name
        text role "IO or ADMIN"
        boolean is_active
    }
    cases {
        uuid id PK
        uuid owner_id FK
        text crime_number
        date incident_date
        text station
        text district
        text description
        text status "OPEN or CLOSED"
        text evidence_folder "set once"
    }
    case_assignments {
        uuid id PK
        uuid case_id FK
        uuid user_id FK
        uuid assigned_by FK
        timestamptz revoked_at
        uuid revoked_by FK
    }
    evidence {
        uuid id PK
        uuid case_id FK
        text original_filename
        text relative_path
        text file_format
        bigint size_bytes
        text sha256
        text category
        text provenance_note
        uuid ingested_by FK
        text processing_status
    }
    entities {
        uuid id PK "derived from type and value"
        text entity_type
        text normalized_value
    }
    entity_occurrences {
        uuid id PK
        uuid entity_id FK
        text entity_type FK
        uuid case_id FK
        uuid evidence_id FK
        text source_reference
        text observed_value
        timestamptz occurred_at
        text extraction_method
        uuid recorded_by FK
    }
    findings {
        uuid id PK
        uuid case_id FK
        text finding_type
        text description
        text origin "AI or INVESTIGATOR"
        text model_version
        numeric confidence
        text status
        uuid superseded_by FK
        uuid created_by FK
        uuid reviewed_by FK
    }
    finding_sources {
        uuid finding_id PK, FK
        uuid case_id FK
        uuid evidence_id PK, FK
        text source_reference PK
    }
    audit_events {
        bigint seq PK
        timestamptz occurred_at
        uuid actor_id FK
        text computer_name
        text action
        text outcome
        uuid case_id FK
        text target_type
        uuid target_id
        jsonb metadata
        text prev_hash
        text entry_hash
    }
```

### Decisions

| Topic | Decision and reason |
|---|---|
| Roles | A `role` column on `users`. FR-1.2 needs exactly one role per user, which `roles` and `user_roles` tables would not guarantee. |
| Entities | One shared `entities` table and `entity_occurrences` per case (approved, T6 decision A). This replaces the per-officer `entities` draft and the ENH-004 `entity` table. `entity_link` can be added later. |
| Findings | One `findings` table (approved, T6 decision B). ENH-006 extends it instead of adding `indicator_finding`. |
| `finding_sources` | A table instead of a JSON list, so the database checks every cited evidence row. It holds references only, not findings. |
| Keys | UUIDv7 (time-ordered). Exceptions: `entities.id` is derived from type and value; `audit_events.seq` is a gapless number, because the hash chain needs one order; `finding_sources` uses its natural key. |
| Crime number | Not unique. OQ-7 is open, and a unique rule would tell an officer that a hidden case exists. |
| Names | `evidence` and `audit_events` are the drafts' `evidence_files` and `audit_log`. |
| Migration tool | Numbered SQL files and a small runner. Alembic would add SQLAlchemy, which nothing else needs. |

### Case isolation

- **Investigating Officer (IO):** may open cases they own or are actively assigned to.
- **Owner:** the IO who created the case. Only the owner changes its status, sets its folder, and assigns or revokes other IOs. Ownership cannot be transferred yet.
- **Administrator:** cannot open cases (FR-1.3). Reads the audit log.

Two independent checks apply. The service layer authorises the user for the case first, and its queries only accept the result of that check. PostgreSQL row-level security then repeats it. The user is set for one transaction at a time, so it cannot carry over to the next request on a pooled connection. With no user set, no row is visible.

A shared entity is visible only through an occurrence in a case the user can open. The table stores nothing but type and value, and the application ignores whether an entity already existed, so an officer cannot learn that another case contains it. A missing case and a forbidden case give the same error.

### Relationships and deletion

- Child rows reference `(case_id, id)`, so an occurrence or finding source cannot cite evidence from another case.
- Every foreign key refuses deletion, and the application has no DELETE permission on any table. Cases close, assignments are revoked, findings are rejected or superseded.
- No retention period is implemented. Removing data needs an owner-run procedure and a policy decision.

### Status changes

| Finding from | To |
|---|---|
| AI_GENERATED | INVESTIGATOR_REVIEWED, REJECTED, SUPERSEDED |
| INVESTIGATOR_REVIEWED | VERIFIED, REJECTED, SUPERSEDED |
| VERIFIED | SUPERSEDED |
| REJECTED, SUPERSEDED | none |

AI findings always start as AI_GENERATED; an investigator's own start as INVESTIGATOR_REVIEWED. The database sets the starting status and the reviewer, whatever the caller sends. Verifying needs at least one source, and sources are frozen after a decision. VERIFIED means an officer checked the finding against its sources, not that anyone is guilty (FR-8.6).

Evidence: REGISTERED to CONFIRMED, NEEDS_OCR or UNSUPPORTED; NEEDS_OCR to CONFIRMED; CONFIRMED to PROCESSING; PROCESSING to PROCESSED or FAILED; FAILED to CONFIRMED. These are enforced by the service; the database checks only that the value is valid.

### Evidence integrity

The backend opens the file read-only, computes its SHA-256 and stores metadata, never contents. The file must lie inside the case folder. The application cannot change a stored hash, path or case. An integrity check hashes the original again. A changed file is registered as a new row.

### Audit

- Each change and its audit event are written in one transaction. Refused attempts are recorded separately as DENIED.
- The database sets the sequence, time, actor and hash. The application can only insert, and only some columns.
- Metadata accepts fixed keys with codes, counts and flags, so names, numbers and paths do not fit.
- `python -m app.db.admin verify-audit` checks the chain. It detects edited, removed or inserted entries. It does **not** detect that the newest entries were cut off, or a chain rebuilt by someone with owner access.

### Permissions of `tnpg_app`

| Table | Read | Add | Change |
|---|---|---|---|
| users | yes | no | no |
| cases | yes | yes | status, evidence_folder |
| case_assignments | yes | yes | revoked_at, revoked_by |
| evidence | yes | yes | processing_status, category |
| entities, entity_occurrences, finding_sources | yes | yes | no |
| findings | yes | yes | status, superseded_by |
| audit_events | administrators only | yes | no |

Row-level security narrows all of these except `users`. Nothing grants DELETE. A new table gets SELECT and INSERT by default, so each migration must revoke and grant explicitly, and enable row-level security on any table with a `case_id`; `verify` reports one that does not.

### Indexes

| Index | Query it serves |
|---|---|
| cases (owner_id, last_activity_at) | An officer's case list |
| case_assignments (user_id), active only | The same, for assigned cases |
| case_assignments (case_id, user_id), active only, unique | One active assignment per officer |
| evidence (case_id, relative_path, sha256), unique | Inventory; no duplicate registration |
| entity_occurrences (entity_id, case_id) | Links between cases; entity visibility |
| entity_occurrences (case_id, evidence_id) | Occurrences in a case |
| findings (case_id, status) | Findings list |
| finding_sources (case_id, evidence_id) | Findings that cite a file |
| audit_events (case_id, seq), (actor_id, seq) | Audit viewer filters |

### Known limitations

- `bank_transactions.txn_time` and all record tables except `cdr_records` are still drafts.
- Audited transactions commit one at a time, because the chain needs one order. Bulk imports must write one event per file, not per row.
- Matching on a person's name is weak and is only a lead.
- Row-level security guards against query mistakes. Code running inside the API could set another user, so it does not protect against a compromised backend.

## 12. Login and settings as built (T7, 2026-12-22)

Source: `backend/migrations/0002_login_and_settings.sql`. Behaviour: `backend/README.md`, "Login and users".

| Table | Columns | Notes |
|---|---|---|
| `user_credentials` | user_id (primary key and foreign key), password_hash, must_change, failed_attempts, locked_until, changed_at | One row per user, separate from `users` so that reading a name never reads a hash |
| `settings` | key, value (integer), updated_by, updated_at | Holds `idle_lock_minutes` (default 30, allowed 1 to 480) |

- **No `sessions` table.** The draft in section 2 had one. Sessions are held in the sidecar's memory instead: closing the application ends them all, and no token is stored. FR-1.4 is met by the backend refusing every request from a locked session.
- **Row-level security:** a credential row is visible only to its own user, to an administrator, or during a login to that account. Users and settings can be read by the application and changed only by an administrator.
- **`tnpg_app` may now also:** add users and change `is_active`; add credentials and change every column except `user_id`; change the setting's value. Username, name and role cannot be changed after creation.
- **Role changes** are not supported. An officer who becomes an administrator gets a second account, so the audit log stays unambiguous.

## 13. Evidence inventory as built (T8, 2026-12-22)

Source: `backend/migrations/0003_evidence_inventory.sql`. Routes: `backend/README.md`, "Cases and evidence".

| Column | Meaning |
|---|---|
| `evidence.file_type` | CSV, EXCEL, PDF_TEXT, PDF_SCANNED, IMAGE, TEXT or UNSUPPORTED, from the content (FR-3.1) |
| `evidence.category` | Record type (FR-3.4). Empty until the content can be read, for example before OCR |
| `evidence.status_reason` | Why a file needs OCR or is unsupported (FR-3.5): NO_TEXT_LAYER, EMPTY, DAMAGED, PASSWORD_PROTECTED, UNKNOWN_FORMAT, TOO_SLOW |
| `cases.last_activity_at` | Time of the latest audited event on the case (FR-2.3). `updated_at` still means the case record itself changed |

- **"Ready" in FR-3.2 is REGISTERED.** A file moves to CONFIRMED only when the officer chooses it. Files that need OCR or are unsupported cannot be confirmed.
- **Record types** are detected by counting recognised column names; at least three must match and one type must lead. Otherwise the type is OTHER. It has been tried on synthetic files only (OQ-4).
- **A changed file** becomes a new row; the earlier version stays.

## 14. CDR import as built (2026-12-22)

Source: `backend/migrations/0004_cdr_import.sql`. Rules, codes and limits: `CDR_IMPORT.md`.

```mermaid
erDiagram
    evidence ||--o{ import_runs : "is imported by"
    import_runs ||--o{ cdr_records : produced
    import_runs ||--o{ import_rejects : refused
    import_runs |o--o| import_runs : "is superseded by"
```

| Difference from the drafts | Reason |
|---|---|
| Counts: read = imported + rejected + duplicate | Repeated lines are shown separately from faulty ones |
| `import_runs` stores the hash, parser version, times and failure code | One row explains any record's origin, also after a failure |
| Rejected lines are kept in full, not as an excerpt | Nothing is discarded; the API still lists only number, reason and field |
| Batched inserts instead of `COPY` | PostgreSQL does not support `COPY FROM` with row-level security |
| Indexes exist before the load | 100,000 rows take 5.3 seconds in total, so rebuilding them is not worth it |

`tnpg_app` may add rows to the three tables and complete a run once. A trigger refuses any other change, and the insert policies accept rows only for a run that is still running.
