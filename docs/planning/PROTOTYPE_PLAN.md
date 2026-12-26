# PROTOTYPE_PLAN

## 1. Two different prototypes

| | Clickable UI prototype | Functioning technical prototype |
|---|---|---|
| Purpose | Show screens and flow (useful for the abstract and for officer feedback) | Prove the real pipeline works |
| Data | Hard-coded sample content | Real files in, real database, real model |
| Deadline | Fri 25 Dec (screens for the abstract) | Sun 10 Jan (steps 1-10) |
| Honesty rule | Must be labelled "mock" wherever shown | Never describe unfinished features as working |

## 2. First end-to-end workflow (your 10 steps) with requirement mapping

| Step | What must really work | Can be mocked at first | Requirements | How to test |
|---|---|---|---|---|
| 1 Officer login | Real password hashing, roles, session | Pretty login screen | FR-1.1-1.3 | Wrong password fails; Admin blocked from chat route |
| 2 Create case | Real case record, owner | Status list styling | FR-2.1, 2.3 | Case appears in list after restart |
| 3 Select evidence folder | Native picker, 1:1 link | - | FR-2.2 | Second folder for the same case is refused |
| 4 Scan and inventory | Real scan, type detection, inventory table | OCR status (all "unsupported" until Tier C) | FR-3.1, 3.2 | Fixture folder with all file kinds |
| 5 SHA-256 hashes | Real hashes at first read; folder read-only | - | FR-4.1, 4.2 | Compare with independent sha256sum; folder snapshot unchanged |
| 6 Officer confirmation before parsing | Backend refuses unconfirmed parse | - | FR-3.3 | Direct API call to parse unconfirmed file fails |
| 7 Parse sample CDR | Real parser for one layout (CSV, with metadata lines), reject handling, import summary | Other layouts, XLS | FR-5.1, 5.5, 5.6 | Row counts reconcile; random row traces to source row |
| 8 Store structured records | Real PostgreSQL rows with source links | Indexes tuning | FR-5.5, 14.1 | SQL count equals import summary |
| 9 Ask a question | Real local model with one or two real tools (top contacts, calls in window) | Tamil polishing, follow-ups | FR-7.1, 7.2 (basic), 15.4 | Ask 5 English questions with known answers |
| 10 Answer with exact source references | Citation ids and the verifier; "not in the data" refusal | Rich citation UI | FR-7.3, 7.4 | Check every citation resolves; one unanswerable question is refused |

Throughout: an audit entry for steps 1-9 (FR-13.1).

## 3. What the first demonstration should show (5 minutes)

1. Login as IO; create a case; pick the folder; show the inventory and hashes.
2. Confirm and parse a CDR with a metadata header; show the import summary including a rejected row with its reason.
3. Ask in English, then Tamil: top contacts for a number; show citations and open a source row.
4. Ask something the data cannot answer; show the refusal.
5. Show the audit log entries for the session; show that the evidence folder hash is unchanged.
6. (If ready) generate a letter with a Tamil request and show the new version on regeneration.

## 4. Build order inside the prototype

Database + backend skeleton -> auth -> case/folder -> scan/hash -> parser for one CDR layout -> tools for 2 queries -> model adapter -> verifier -> chat UI -> audit view. Each step lands with its tests.

## 5. Milestone definition

"First prototype milestone" is reached when a person who did not write the code can run steps 1-10 on a clean Windows profile using the synthetic dataset, with network disabled, and all step checks above pass. Until each check has been run, we say it is not reached.

## 6. Enhancement addendum 2026-12-22 (v1.0 reconciliation; Architecture v1.0 approved 22 Dec 2026)

**Authoritative workflow:** the 10 steps in section 2 above. (A different step list shown in a chat summary on 22 Dec was wrong and is withdrawn; this file governs.)

Where the P0 enhancements attach to those steps. Nothing in the 10-step milestone depends on P1 or P2 items.

| Step | P0 enhancement content at the 10 Jan milestone |
|---|---|
| 5 SHA-256 hashes | ENH-002: file hashes are stored and available for provenance |
| 9 Ask a question | ENH-003 (minimal): language detection, phone/date/numeral normalisation, glossary terms for the two tools; ENH-002: the tool call is written to the audit log (FR-13.1), and its audit-log id is kept |
| 10 Answer with exact source references | ENH-001 (minimal verifier): cited ids exist, values equal tool output, refusal when data is absent; ENH-002: answer stores file hashes, tool-call audit ids, model id, verifier result |

Not in the 10 Jan milestone: `analysis_run` (ENH-007, P1), entity store (ENH-004), timeline (ENH-005), explainable indicators (ENH-006), replay (ENH-010, Future scope). Verifier hardening (case-scope check, repair attempt, mutation tests, metrics), the full Tamil evaluation set and Tamil polishing belong to Phase 4.

## 7. Prototype acceptance checklist (10 Jan milestone; none of these has been run yet)

Run by a person who did not write the code, on a clean Windows profile, with the network disabled, using the synthetic data.

| # | Check | Pass condition |
|---|---|---|
| 1 | Login | Wrong password fails; Admin cannot open the chat route |
| 2 | Create case | Case still listed after restart |
| 3 | Folder | A second folder for the same case is refused |
| 4 | Scan | Inventory matches the fixture folder, all file kinds |
| 5 | Hashes | SHA-256 equals an independent `sha256sum`; evidence folder snapshot unchanged |
| 6 | Confirmation | Direct API call to parse an unconfirmed file fails |
| 7 | CDR parse | Metadata lines above the header handled; row counts reconcile; a rejected row shows its reason; a random row traces to its source line |
| 8 | Storage | SQL row count equals the import summary |
| 9 | Question | English questions Q1 to Q5 of `benchmark/BENCHMARK_CDR_SYNTHETIC_v0.md` answered through a real tool; the call is in the audit log |
| 10 | Citations | Every citation resolves to its source row; each answer's cited rows match the benchmark's expected rows; one injected wrong citation is rejected by the verifier; Q6 to Q10 each produce a refusal with no invented value |
| 11 | Provenance (ENH-002) | Each answer has file hashes, tool-call audit ids, model id and verifier result |
| 12 | Language (ENH-003, minimal) | A mixed-language question with a Tamil numeral date or an unusual phone format reaches the tool with the correct arguments (to be defined with the Tamil reviewer) |
| 13 | Offline | Whole run with the network disabled; no outbound connection recorded |
| 14 | Audit | Entries exist for steps 1 to 9; the append-only protection test fails to edit or delete |
| 15 | Reporting honesty | The benchmark result is reported as counts on 10 questions, not as an accuracy claim; anything not run is labelled not run |
