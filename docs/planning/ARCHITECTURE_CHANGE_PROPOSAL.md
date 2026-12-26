# ARCHITECTURE_CHANGE_PROPOSAL

Status: **Architecture v1.0 FORMALLY APPROVED on 22 Dec 2026 (Asia/Calcutta, approval instruction received 19:23 IST)**; decisions D-ENH-1 to D-ENH-6 approved (section 8). Documentation only; no code.
Evidence base: EXISTING_SOLUTIONS_DETAILED_COMPARISON.md, RESEARCH_GAPS_VALIDATION.md, PROPOSED_INNOVATIONS.md.

## 1. Decision on the core architecture

**Keep:** one local LLM + deterministic tools + code verifier, Electron/React UI, FastAPI sidecar on 127.0.0.1, bundled PostgreSQL, audit log with hash chain.

Why no change is justified by the evidence:
1. Nothing we found shows a multi-agent design is needed. The sources that relate to reliability (knowledge-graph-with-deterministic-UIDs paper, abstract; ALCE citation findings, abstract) point to **constraining the model with deterministic data and checking its output**, which is what our design does.
2. The PDF lists tasks, not agents (AGENTIC_AI_DESIGN section 1). More agents would add latency and failure modes on modest hardware (hardware unknown, OQ-3).
3. Vendor "agentic" claims (WINGS' nine named agents) are marketing-level descriptions; we have no evidence they work better.

We add **logical components inside existing modules**, not new processes or services. No new database engine, no graph DB, no message queue.

## 2. Evaluation of components A to G

| | Proposed component | Decision | Where it lives | Reason | Cost |
|---|---|---|---|---|---|
| A | Evidence Provenance Service | **Adopt as a library, not a service** (ENH-002) | M2 + M7 | PDF already needs hashes (FR-4.x), model version in audit (FR-15.9). A separate service would be a process to package for no gain. | Low |
| B | Unified Entity and Relationship Engine | **Adopt, reduced** (ENH-004) | M4 | Needed for FR-8.1/8.3 joins. Tables `entity`, `entity_link`; no graph DB. Graph picture is P1. | Medium |
| C | Investigation Timeline Engine | **Adopt as a SQL view + tool** (ENH-005) | M4 | Cheap with normalised tables; strong demo value. | Low |
| D | Evidence Citation Verification Layer | **Adopt, already in design; harden** (ENH-001) | M5 | It is the core of FR-7.3/7.4/15.4. Add: ID-existence check, value-match check, case-scope check, unit tests with mutation. | Medium |
| E | Explainable Analytics Engine | **Adopt as rule modules with a common output schema** (ENH-006) | M4 | FR-8.4/8.5/8.6. Rules have id, parameters, evidence rows. No ML. | Medium |
| F | Tamil-English Language Handling Layer | **Adopt as a layer in M5** (ENH-003) | M5 | FR-7.2/15.3. Glossary, normalisation, language detection; i18n for UI strings. | Medium |
| G | Reproducible Analysis and Audit Service | **Adopt as `analysis_run` table + audit link** (ENH-007, P1); replay is ENH-010 (P2 / Future scope) | M7 | Extends FR-13.1. Not a separate service. | Low (record), Medium (replay) |

None of A-G is a new deployable component. The deployment diagram is unchanged.

## 3. Updated component diagram (changes marked +)

```
UI: Login | Cases | Inventory | Import summary | Chat | Links | Documents | Admin
    + Entity page / graph view (P1)   + Timeline view (P1)   + Indicators panel (P1)
        |
API layer (FastAPI routers, auth, role check, audit hook, case-scope check)
        |
 Case/Evidence | Parsers      | Analysis (M4)                       | Agent (M5)                       | Reporting | Audit/Admin
 scan, hash,   | CDR, IPDR,   | profiles, correlation               | LLM client, tools, verifier      | templates | append-only log
 inventory     | CAF, bank,   | + entity/entity_link (B)            | + citation verifier hardened (D) | DOCX/PDF  | model registry
 + provenance  | OCR(opt)     | + timeline view (C)                 | + language layer (F)             |           | + analysis_run (G)
 lib (A)       |              | + rule indicators w/ explanation(E) |                                  |           |
        |                                       PostgreSQL (unchanged engine)
```

## 4. Changes by document (all additive; no section deleted)

| Document | Change |
|---|---|
| MODULE_BREAKDOWN | M2 gains provenance helper; M4 gains entity store, timeline, indicator framework; M5 gains hardened verifier and language layer; M7 gains analysis_run (ENH-007) and, as Future scope, a replay checker (ENH-010) |
| DATABASE_DESIGN | New tables: `entity`, `entity_link`, `analysis_run`, `indicator_finding`; view `timeline_event`; extra columns on answer/document records for provenance ids |
| AGENTIC_AI_DESIGN | Add tools `get_timeline`, `get_entity_profile`, `run_indicator`; refusal/abstain path; verifier checks list; language-layer duties |
| DATASET_AND_TESTING_STRATEGY | Citation precision/recall and fabricated-rate metrics; verifier mutation tests; entity-resolution and timeline timezone tests; replay failure-control test; bilingual evaluation matrix |
| SECURITY_AND_PRIVACY_PLAN | New entity data is case data: same isolation and encryption; linked-case entity lookup only for the IO's own cases (FR-7.3); analysis_run stores parameters and hashes, not extra copies of evidence; indicator output always labelled "indicator, not conclusion" |
| REQUIREMENT_TRACEABILITY_MATRIX | Append a separate ENH section; official 75 rows untouched |

## 5. New and changed data model (summary; exact columns decided at build time)

| Table / view | Purpose | Notes |
|---|---|---|
| `entity` | normalised number/account/IP/IMEI/person-name per case | normalisation functions, type, canonical value |
| `entity_link` | edge between two entities with type and basis | each row has `evidence_row_ids` (array or join table) |
| `analysis_run` | one deterministic tool execution | tool, params JSON, input file hashes, output hash, code version, model id (nullable), user, timestamp |
| `indicator_finding` | output of a rule | rule_id, params, evidence rows, status "for officer verification" |
| `timeline_event` (view) | unified events | event time normalised to one timezone with source timezone kept |

Case isolation (RLS) applies to all new tables. Append-only protection applies to `analysis_run` the same way as the audit log if the team agrees (decision D-ENH-3 below).

## 6. Risks introduced and mitigations

| Risk | Mitigation |
|---|---|
| Scope creep from P1 items | P1 starts only after the 10-step prototype works (Sun 10 Jan); P2 dropped first |
| False entity merges (e.g. numbers with and without +91) | Normalisation unit tests; show basis of every link; allow officer to ignore a link |
| Verifier too strict makes the assistant refuse too often | Measure refusal rate on answerable questions; tune statement granularity |
| Verifier gives false confidence | State plainly in docs: it checks references and values, not whether the reasoning is sound |
| Timezone errors in operator files | Store original string + normalised time; tests with IST/UTC samples |
| Tamil quality on a small model | Bake-off on target hardware before committing; template fallback for answers |
| Replay mistaken for LLM reproducibility | UI wording: replay covers deterministic tools only |

## 7. Decisions needed from the team

| ID | Decision | Recommended |
|---|---|---|
| D-ENH-1 | Approve ENH-001, 002, 003 as P0 | Yes |
| D-ENH-2 | Approve ENH-004, 005, 006, 007 as P1, gated by BOTH the 10 Jan prototype milestone AND completion of the agreed P0 acceptance criteria | Yes |
| D-ENH-3 | Make `analysis_run` insert-only like the audit log | Yes, cheap |
| D-ENH-4 | Graph picture in UI or table-only for the hackathon | Table-first; picture only if time remains |
| D-ENH-5 | ENH-008, ENH-009 and ENH-010 recorded as P2 / Future scope only (ENH-010 is the replay half split from ENH-007) | Yes |
| D-ENH-6 | Provide the CDAMS source (brochure/demo) and its vendor name | Needed to finish the comparison |

## 8. Decision record (team intent, 22 Dec 2026) and ID reconciliation

**Status: APPROVED. Architecture v1.0 formally approved on 22 Dec 2026 (Asia/Calcutta, approval instruction received 19:23 IST).** Recorded wording from the team's review.

| ID | Intended decision |
|---|---|
| D-ENH-1 | Approve ENH-001, ENH-002 and ENH-003 as P0 |
| D-ENH-2 | Approve ENH-004 to ENH-007 as P1, gated by BOTH the 10 Jan prototype milestone AND completion of the agreed P0 acceptance criteria |
| D-ENH-3 | Approve insert-only `analysis_run` records |
| D-ENH-4 | Approve table-first entity investigation |
| D-ENH-5 | Approve ENH-008, ENH-009 and ENH-010 as P2 / Future scope (ENH-010 explicitly included) |
| D-ENH-6 | Keep CDAMS as not verified unless a reliable source is provided |

**ENH-007 reconciliation.** The original ENH-007 combined two features with different priorities: the analysis-run record (P1) and replay (P2). It is now split explicitly, with no change of meaning:

| Feature | ID | Priority | Notes |
|---|---|---|---|
| Per-answer/per-document provenance record (file hashes, audit-log ids of tool calls, model id, verifier result) | ENH-002 | P0 | Does not need the `analysis_run` table |
| Analysis-run record (`analysis_run`, insert-only) | ENH-007 | P1 | Adds a nullable `analysis_run_id` link to provenance records |
| Deterministic replay of recorded runs | ENH-010 (new) | P2 / Future scope | Split out of ENH-007; **needs team confirmation that it falls under D-ENH-5** |

Also aligned to the RTM: ENH-002 is P0 only and ENH-003 is P0 (earlier "P1 extended/extras" wording removed; the extras are a stretch inside the item).
