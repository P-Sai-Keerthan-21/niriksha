# MODULE_BREAKDOWN

The PDF-mandated seven subsystems, with requirement mapping. API paths are proposals.

## M1 Application & Security
- Responsibilities: login, roles, backend permission checks, idle lock, local-only operation, bilingual UI shell, packaging, offline operation.
- Features: login screen; role-based navigation; app lock; language toggle (Tamil/English); settings.
- Internal components: Electron main (process supervisor), auth service, permission decorator, session store, i18n resources, installer config.
- Input/output: credentials -> session token; every request -> allow/deny + audit event.
- APIs: POST /auth/login, POST /auth/lock, POST /auth/unlock, GET /me.
- Tables: users, sessions, settings.
- Dependencies: none upstream; M7 for audit.
- Requirements: FR-1.1-1.4, FR-14.1, 14.3, 15.8, NFR-USE, NFR-SEC.
- Tests: deny-matrix (every route x role), idle-lock timing, port-binding scan, offline run.

## M2 Case & Evidence Management
- Responsibilities: cases, one-folder link, scan, inventory, hashing, read-only access, integrity re-verify.
- Features: create/list/reopen cases; folder picker; inventory table; confirm subset; "verify integrity" action.
- Components: case service, folder scanner (excludes the output folder), file-type sniffer, hasher.
- I/O: folder path -> inventory rows {name, type, size, status, sha256, first_read_at}.
- APIs: POST/GET /cases, POST /cases/{id}/folder, POST /cases/{id}/scan, GET /cases/{id}/inventory, POST /cases/{id}/verify.
- Tables: cases, case_folders, evidence_files.
- Dependencies: M1.
- Requirements: FR-2.1-2.3, FR-3.1-3.3, 3.5(with M3), FR-4.1-4.2.
- Tests: fixture types incl. mis-named; before/after folder snapshot; SHA-256 known vectors.

## M3 Document Processing Engine
- Responsibilities: classify record types; parse CDR/IPDR/CAF/bank; import summaries; optional OCR; resumable jobs.
- Features: header-row detection; layout profiles per operator/bank; reject handling; job progress.
- Components: classifier, parser registry, layout profiles, bulk loader (COPY), reject logger, job runner, OCR adapter (Tier C).
- I/O: confirmed files -> rows in cdr_records, ipdr_records, caf_records, bank_transactions with source links.
- APIs: POST /cases/{id}/parse, GET /jobs/{id}, GET /cases/{id}/imports.
- Tables: jobs, job_items, import_runs, import_rejects, cdr_records, ipdr_records, caf_records, bank_transactions, ocr_extracts.
- Dependencies: M2.
- Requirements: FR-3.4, FR-3.5, FR-5.1-5.6, FR-6.1-6.5, NFR-PERF, NFR-REL.
- Tests: per-layout fixtures, invalid rows, invariant read = accepted + rejected, 100k and 1M rows, kill-and-resume.

## M4 Intelligence & Correlation Engine
- Responsibilities: deterministic analysis and cross-case links.
- Features: number profile; top contacts, busiest days, window queries, first/last call per day, unique vs repeat; call-bank match; IP match; forwarding, night, spike; credit-then-debit, round amounts; common-entity links.
- Components: entity normalisers (phone, IMEI, account, IP), entity index, analysis queries, rule engine with configurable thresholds, finding builder (indicator wording + citations).
- I/O: case id + parameters -> result rows + citation ids.
- APIs: internal service functions exposed to M5 as tools; GET /cases/{id}/links.
- Tables: entities, entity_occurrences, findings.
- Dependencies: M3.
- Requirements: FR-2.4, FR-8.1-8.6, FR-9.1 (gap detectors).
- Tests: planted patterns with ground truth; normalisation variants; clean-data false-positive rate; owner isolation.

## M5 Agentic AI Engine
- Responsibilities: local model client, chat, tool calling, citation verifier, memory, guidance, legal-on-request.
- Features: Tamil/English/mixed chat; follow-ups; "what next?"; case summary; advisory legal suggestions on request only; refusal when data is absent.
- Components: LLM adapter, tool registry, orchestrator loop, answer schema + verifier, conversation memory + summariser, language handler, legal reference lookup, guardrail prompts.
- I/O: question + case id -> verified answer with citations, or a refusal.
- APIs: POST /cases/{id}/chat, GET /cases/{id}/chat.
- Tables: chat_messages, chat_summaries, model_registry (read), legal_reference.
- Dependencies: M4, M2, M7.
- Requirements: FR-6.5, FR-7.1-7.5, FR-9.1-9.3, FR-10.1-10.2, FR-11.1-11.3, FR-14.2, FR-15.1-15.5, 15.11-15.12.
- Tests: AI-eval sets (accuracy, Tamil/English/mixed, refusal, fabrication), red-team (injection, cross-case, unprompted legal), verifier unit tests.

## M6 Reporting Engine
- Responsibilities: templates and document generation with versioning.
- Features: report, official letter, email draft; template upload and reuse; missing-field questions; PDF + DOCX; plain text email; output folder.
- Components: template store, placeholder resolver, renderers, document profiles (report vs letter/email), versioner.
- I/O: document request + template + case data -> file + version row + hash.
- APIs: POST /cases/{id}/documents, GET /cases/{id}/documents, POST /templates.
- Tables: templates, documents, document_versions.
- Dependencies: M5 (intent), M4/M2 (data), M7.
- Requirements: FR-4.3, 4.4, FR-12.1-12.6.
- Tests: exact disclaimer, absent fields in letters, no unfilled placeholders, regenerate creates a new version, Tamil rendering, rescan ignores output.

## M7 Audit & Administration
- Responsibilities: append-only audit, admin tools, model registry, anonymised export.
- Features: audit viewer and export; user management; model version/hash registration; anonymised case-data export (scope pending OQ-1, OQ-6).
- Components: audit writer (hash chain), chain verifier, user admin, model registry, anonymiser.
- APIs: GET /admin/audit, POST /admin/audit/export, /admin/users, /admin/models, POST /admin/export-anonymised.
- Tables: audit_log, model_registry, users (shared).
- Dependencies: M1.
- Requirements: FR-13.1-13.3, FR-15.2, 15.6, 15.7, 15.9, 15.10.
- Tests: update/delete attempts fail; chain verification detects tampering; redaction recall on synthetic PII; model hash mismatch refused.

## Requirement coverage check
Every FR/NFR ID appears in REQUIREMENT_TRACEABILITY_MATRIX.md with one owning module; a script check of the IDs is described in DATASET_AND_TESTING_STRATEGY.

## Enhancement addendum 2026-12-22 (approved with Architecture v1.0)

| Module | Added responsibility | ENH | Priority |
|---|---|---|---|
| M2 Case & Evidence | Provenance helper: collect file hashes, audit-log ids of tool calls, model id and verifier result for each answer or document | ENH-002 | P0 |
| M4 Intelligence & Correlation | Entity and entity_link store; timeline_event view; rule-based indicator framework with common output schema | ENH-004, 005, 006 | P1 |
| M5 Agentic AI | Hardened citation verifier incl. refusal path; Tamil-English glossary, normalisers, language detection; tools get_timeline, get_entity_profile, run_indicator | ENH-001, 003 (P0); tools P1 | P0/P1 |
| M6 Reporting | Future scope only: verified bundle export, redacted variants | ENH-008, 009 | P2 |
| M7 Audit & Admin | analysis_run record (insert-only) | ENH-007 | P1 |
| M7 Audit & Admin | Replay checker for deterministic tools (Future scope) | ENH-010 | P2 |

Official requirement coverage above is unchanged. Optional work must not delay mandatory acceptance tests.
