# MASTER_PROJECT_EXECUTION_PLAN

Status and plan for T11 to T15. Written 23 Dec 2026 after inspecting the repository and running its tests. **Plan only: no code, database, model, package or official requirement was changed.** It is not approved yet; decisions are in section 14.

This document says what is done, what comes next, and in which order. Each stage gets its own detailed plan (tests, files, interfaces) just before it starts. Details that other documents already hold are linked, not repeated.

> **Update, 23 December 2026:** the plan was carried out in large parts. The current state is in `PROJECT_COMPLETION_ASSESSMENT.md` and `docs/FINAL_PROJECT_STATUS.md`. The text below describes the state before that work and is kept as it was.

## 1. Summary

- **The backend for one evidence type (CDR) is solid.** Login, cases, evidence scan, CDR import, seven queries, citation checking and the assistant's service exist. All 354 tests were run on 23 Dec: 353 passed, and 1 was skipped because it starts a real model.
- **There is no application yet.** No frontend, no Electron window, no installer. An officer cannot use anything today.
- **The T11 to T15 list does not cover all mandatory requirements.** It has no work for IPDR, CAF and bank statements, correlation and patterns, guidance and legal suggestions, document generation, or the anonymised export. Section 5 adds them as packages N1 to N5.
- **First correction:** misread questions (stage A). A new test found six more kinds of wrong reading, besides the ten already known (section 4.2).
- **Nearest deadline:** the abstract, due Sunday 27 Dec. It is not part of the brief.

### Dates

| Date | What |
|---|---|
| Sun 27 Dec 2026 | Abstract due |
| Sun 10 Jan 2027 | Prototype milestone: 10 steps, 15 checks (`PROTOTYPE_PLAN.md`, sections 2 and 7) |
| Thu 21 Jan | Feature complete |
| Tue 26 Jan | Code freeze |
| Fri 29 Jan | Event |

## 2. Status of T1 to T10

Checked against code and tests, not against earlier reports.

| Task | What it really contains | State | Known gaps |
|---|---|---|---|
| T1 | Git folder, `.gitignore` | Done | **No commit exists.** Nothing can be restored |
| T2 | PostgreSQL 18.7 in `pgsql/`, 127.0.0.1:55432 | Done | First owner password was briefly in a file |
| T3 | Start, stop, ownership of PostgreSQL | Done | After a forced kill of the sidecar, PostgreSQL keeps running |
| T4 | FastAPI sidecar, launch token | Done | |
| T5 | Restricted role `tnpg_app` | Done | |
| T6 | Schema, cases, evidence, entities, findings, audit | Done | Entities, findings and audit have no routes |
| T7 | **Login and users**, then case and evidence routes | Done | |
| T8 | CDR import | Done for CSV and other delimited text | **No Excel**, although FR-5.1 requires it |
| T9 | Seven queries about calls | Done | |
| T10 | Citation checking | Done | |

The brief calls T7 "evidence scanning". That work exists, but it was built in T6 and with the case routes. Only the label differs.

**Test run, 23 Dec 2026, development PC:**

| Part | Command (from `backend/`) | Result |
|---|---|---|
| Without database | `.venv\Scripts\python.exe -m unittest discover -s tests -t . -b` | 354 found, 185 passed, 169 skipped, 30 s |
| All, with real PostgreSQL, 5 groups at once | Local helper script, not in the repository; same tests with `TN_PG_INTEGRATION=1` | 336 passed, 1 skipped, 1 failed, 16 not started, 107 s |
| The two affected groups alone | As above, one at a time | All 18 passed, 39 s |

The two failures come from running groups side by side: one test counts all database connections, and two groups created their databases at the same moment. The suite is reliable only when these run alone (issue K6).

## 3. Status of T11, stages A to G

Design: `T11_ORCHESTRATION_ARCHITECTURE.md`. Steps 1 to 4 of T11 (service, Ollama connection, tool form, checks, T9 calls, T10, audit, three endpoints) exist with 97 tests. They will not be rebuilt.

| Stage | Content | State on 23 Dec |
|---|---|---|
| A | Reading check | **Not started.** Defects confirmed again (4.2) |
| B | One ID for all audit events of a question, clear error for a lost database | **Not started.** Only the two assistant events carry `question_id` |
| C | Comparison of the three candidates | Prepared: script, 164 questions, limits. **No candidate downloaded** |
| D | Model choice, offline run | Not started. `model.json` names a coding model as placeholder, `evaluated: false` |
| E | Tamil answers | Not started. Every answer is in English |
| F | Stored conversations, follow-up questions | Not started, no tables. This is T12 |
| G | Chat screen | Not started. This is part of T13 |

Corrections to the brief:

- The question set has grown from 96 to **164** questions (41 meanings in 4 language forms).
- "Tamil response generation" stays as approved: **code writes the answer** from checked values, in both languages. The model never writes facts (decision D2).

## 4. What must be corrected first

### 4.1 Order

| # | Correction | Why first |
|---|---|---|
| 1 | Reading check (stage A) | A true, cited, verified answer to the wrong question is the most dangerous error of this product |
| 2 | A first local commit | All work is one unprotected copy. A mistake could destroy it. **Needs your approval** |
| 3 | Audit ID and database error (stage B) | Small, and later stages build on it |
| 4 | CDR files in Excel format (N1) | Mandatory gap inside a task reported as complete |

### 4.2 Wrong readings accepted today

Invented model replies given to the real function `tools.interpret` on 23 Dec. No model took part. `N` is a synthetic number from the question.

| Question | Model's reading | Result |
|---|---|---|
| Calls of N between 1 PM and 3 PM | 01:00 to 03:00 | Accepted |
| Calls of N yesterday | No day | Accepted |
| How many calls did N receive? | Outgoing | Accepted |
| Calls of N the day before yesterday | Yesterday's date | Accepted |
| Calls of N today | Three days ago | Accepted |
| Calls placed by N | Incoming | Accepted |
| SMS sent to N | Voice calls | Accepted |
| Calls of N in the last 7 days | The whole year | Accepted |
| N ku vandha calls ethana ("how many calls came to N", wording not reviewed) | Outgoing | Accepted |

The first three are the cases of the brief and were known. The other six are new. Together with `T11_ORCHESTRATION_ARCHITECTURE.md`, section 2.4, that makes 16 different cases. All become failing tests before stage A changes any code.

## 5. Mandatory work missing from T11 to T15

| New package | Requirements | Content |
|---|---|---|
| **N1 Parsers** | FR-3.4, 5.1 to 5.6 | Excel for CDR; IPDR; CAF as CSV, Excel, PDF; bank statements as CSV, Excel, PDF; the same import summary and source links |
| **N2 Links and indicators** | FR-2.4, 8.1 to 8.6 | Same number, IMEI, account, name or IP in other cases; full number profile; calls near bank transactions; IP matches; call forwarding, night activity, spikes, credit then debit, round amounts |
| **N3 Guidance and legal** | FR-9, FR-10 | Next steps from gaps in the evidence; case summary; legal provisions only on request, from a fixed reference table |
| **N4 Documents** | FR-4.3, 4.4, FR-12 | Templates, missing-field questions, DOCX, PDF, text drafts, versions, hashes, output folder |
| **N5 Administration** | FR-13.3, 15.2, 15.6, 15.9 | View and export the audit log; anonymised export; record of the model in use |

T13 lists screens for reports and entity analysis, but without N2 and N4 they would have nothing to show.

## 6. Official requirements

Source: the official PDF. It was read again on 23 Dec; `check_consistency.py` confirms 75 rows (66 mandatory, 5 optional, 4 non-functional) and identical IDs.

| Mark | Meaning |
|---|---|
| DONE | Works in the backend and is tested; needs no screen of its own |
| SCREEN | Backend works and is tested; the screen is missing |
| PART | A part is built |
| NONE | Not built |

| | DONE | SCREEN | PART | NONE |
|---|---:|---:|---:|---:|
| Mandatory functional (66) | 6 | 7 | 26 | 27 |
| Optional (5) | 0 | 1 | 0 | 4 |
| Non-functional (4) | 0 | 0 | 3 | 1 |

**No requirement is accepted yet**, because acceptance needs the finished application.

| ID | State | What is missing | Stage |
|---|---|---|---|
| FR-1.1 | SCREEN | Login screen | T13a |
| FR-1.2 | DONE | | |
| FR-1.3 | DONE | Must be repeated for every new route | all |
| FR-1.4 | SCREEN | Lock screen that covers the display | T13a |
| FR-2.1 | SCREEN | Form | T13a |
| FR-2.2 | SCREEN | Folder picker | T13a |
| FR-2.3 | PART | Chat and documents in the history; officers cannot read any case history yet | T12, N4, T13c |
| FR-2.4 | PART | The query exists, but nothing fills it automatically and there is no route | N2 |
| FR-3.1 | DONE | | |
| FR-3.2 | SCREEN | Inventory table | T13a |
| FR-3.3 | SCREEN | Selection and confirmation | T13a |
| FR-3.4 | PART | Record type of old `.xls` files | N1 |
| FR-3.5 | SCREEN | Reasons in plain words | T13a |
| FR-4.1 | DONE | | |
| FR-4.2 | DONE | | |
| FR-4.3 | NONE | | N4 |
| FR-4.4 | NONE | | N4 |
| FR-5.1 | PART | XLSX and XLS | N1 |
| FR-5.2 | NONE | | N1 |
| FR-5.3 | NONE | | N1 |
| FR-5.4 | NONE | | N1 |
| FR-5.5 | PART | Exists for CDR; pages of PDF files | N1 |
| FR-5.6 | PART | Exists for CDR; screen | N1, T13a |
| FR-6.1 (optional) | SCREEN | | T13a |
| FR-6.2 (optional) | NONE | OCR | Not planned |
| FR-6.3 (optional) | NONE | OCR | Not planned |
| FR-6.4 (optional) | NONE | OCR | Not planned |
| FR-6.5 (optional) | NONE | OCR | Not planned |
| FR-7.1 | PART | Chat window | T13b |
| FR-7.2 | PART | Answers in Tamil; quality with the real model | C, E |
| FR-7.3 | PART | Data from linked cases | N2 |
| FR-7.4 | PART | Reading check; test with the real model | A, C |
| FR-7.5 | NONE | | T12b |
| FR-8.1 | PART | IPDR, CAF and bank parts | N2 |
| FR-8.2 | PART | Unique against repeat contacts as a result of its own | N2 |
| FR-8.3 | NONE | | N2 |
| FR-8.4 | NONE | A search by night hours exists, detection does not | N2 |
| FR-8.5 | NONE | | N2 |
| FR-8.6 | PART | Rules for wording and for stored findings exist; detections do not | N2 |
| FR-9.1 | NONE | | N3 |
| FR-9.2 | NONE | | N3 |
| FR-9.3 | NONE | | N3 |
| FR-10.1 | NONE | Today legal questions are refused | N3 |
| FR-10.2 | NONE | | N3 |
| FR-11.1 | NONE | | T12a |
| FR-11.2 | NONE | | T12b |
| FR-11.3 | NONE | Nothing is stored yet, so nothing can be carried over either | T12a |
| FR-12.1 | NONE | | N4 |
| FR-12.2 | NONE | | N4 |
| FR-12.3 | NONE | | N4 |
| FR-12.4 | NONE | | N4 |
| FR-12.5 | NONE | No sending function exists, but no drafts either | N4 |
| FR-12.6 | NONE | | N4 |
| FR-13.1 | PART | Queries are logged without a reference to the source files; documents and exports | B, N4, N5 |
| FR-13.2 | DONE | | |
| FR-13.3 | PART | Service function without route; no export | N5 |
| FR-14.1 | PART | Desktop application and installer | T13a, T15 |
| FR-14.2 | PART | Recorded run that shows no outside connection | D |
| FR-14.3 | PART | Same, with the network off | D, T15b |
| FR-15.1 | PART | Choice of the model | D |
| FR-15.2 | PART | Name and licence are in `model.json`; full record | D |
| FR-15.3 | NONE | Not shown for any suitable model | C, E, N3, N4 |
| FR-15.4 | PART | Test with the chosen model | D |
| FR-15.5 | PART | Rules for legal text and indicators | N2, N3 |
| FR-15.6 | PART | No training code exists; anonymised export is missing | N5 |
| FR-15.7 | PART | Written statement on the origin of the test data | D |
| FR-15.8 | NONE | Offline package | T15 |
| FR-15.9 | PART | Digest is logged per question; release name and version, documents | D, N4 |
| FR-15.10 | NONE | Model card | D |
| FR-15.11 | PART | Script and questions exist; no run with a candidate | C, D |
| FR-15.12 | NONE | Minimum hardware from measurements | D |
| NFR-PERF | PART | Import of 100,000 rows: 5.3 s, ordinary queries under 1 s, synthetic data. Assistant not measured with a candidate | C |
| NFR-REL | PART | An import is all or nothing and can be repeated; scans and long imports run inside the request | N1 |
| NFR-USE | NONE | Screens in Tamil and English | T13 |
| NFR-SEC | PART | Encryption of the disk is neither checked nor documented | T14 |

### 6.1 Difference between the PDF and our matrix

- **FR-5.3:** the PDF accepts CAF data as "CSV, XLSX or text-layer PDF". Our matrix says only CSV or PDF. **Excel is required.** This plan follows the PDF. Correcting the matrix needs your approval, because the official rows are protected (decision 9).
- The matrix shortens the official text in general. T14 therefore needs a compliance report with the exact wording.

### 6.2 Open questions that block work

| Question (`PROJECT_CHARTER.md`) | Blocks |
|---|---|
| OQ-10 Format and length of the abstract | Abstract, **now** |
| OQ-4 Real layouts of CDR, IPDR, CAF and bank files; rule for call forwarding | N1, N2. Until answered, only invented layouts can be tested |
| OQ-2 Format of document templates | N4. Assumption: DOCX with placeholders |
| OQ-9 Legal texts we may include | N3 |
| OQ-1, OQ-6 What an administrator may see and must anonymise | N5 |
| OQ-3 Demo computer | D, T15 |
| OQ-13 Meaning of "encrypted at rest" | T14 |

## 7. Order of work

Two rules decide the order: first everything for 10 January, then the mandatory rest. Approved enhancements ENH-004 to ENH-007 start only after the milestone **and** the agreed P0 criteria (D-ENH-2).

| # | Stage | Result | Needs first | My working time |
|---|---|---|---|---|
| 0 | Abstract | Text for submission | Format (OQ-10) | 5 to 15 min |
| 1 | **T11-A** | Reading check | Approval | 20 to 45 min |
| 2 | T11-B | Linked audit events, database error | Approval | 10 to 25 min |
| 3 | T15a | Trial: Electron starts the packaged sidecar and PostgreSQL | Packages | 40 to 120 min |
| 4 | T13a | Window, login, cases, evidence, import, search forms | Packages | 60 to 120 min |
| 5 | T11-C | Comparison of the candidates | A; downloads; Tamil review | 30 to 60 min |
| 6 | T11-D | Model choice, model card, offline run | C; your choice | 20 to 40 min |
| 7 | T12a | Conversations and answers stored | B; migration | 20 to 40 min |
| 8 | T13b | Chat screen with sources | T12a, T13a | 30 to 60 min |
| 9 | **Milestone** | The 15 checks, by someone else on a clean Windows profile | 1 to 8 | 20 to 40 min |
| 10 | N1 | Excel, IPDR, CAF, bank | Migration | 90 to 180 min |
| 11 | N2 | Links and indicators | N1; migration | 60 to 120 min |
| 12 | T11-E | Answers in Tamil | Tamil speaker | 20 to 45 min |
| 13 | T12b | Follow-up questions, history | T12a | 30 to 60 min |
| 14 | N4 | Documents | N1; migration; packages | 60 to 120 min |
| 15 | N3 | Guidance, summary, legal | N2; legal texts | 40 to 80 min |
| 16 | N5 | Administration | OQ-1, OQ-6 | 30 to 60 min |
| 17 | T13c | Remaining screens | N2 to N5 | 60 to 120 min |
| 18 | T14 | Security and compliance | 1 to 17 | 60 to 120 min |
| 19 | T15b | Installer, performance, guides, demonstration | T14 | 90 to 180 min |

**Total: about 13 to 28 hours of my working time.** Basis: T3 to T11 took about 5 to 35 minutes each on 22 and 23 Dec, tests included. Screens and packaging are new here, so those estimates are the least certain. The old estimate of 70 person-days for a team of three no longer fits.

**My time is not the bottleneck.** These steps need people and are not included:

- your approvals, and trying each screen
- a Tamil speaker for 123 questions, the word lists, answers and screen texts
- 16 GB of downloads if all three candidates are tested
- a second person and a clean Windows profile for the milestone
- an officer's view on rules, templates and wording

**If time runs short**, cut in this order: optional OCR (not planned anyway), ENH-004 to ENH-007, number of bank layouts, number of document types. Never cut the reading check, citation checking or the offline test.

### What can run side by side

Only work on separate files: backend packages (N1, N2) beside screens, because the API is the contract between them. Migrations are always written one after another.

## 8. T11: remaining stages

Full design in `T11_ORCHESTRATION_ARCHITECTURE.md`; here only results and conditions.

| Stage | Done when |
|---|---|
| A | The 16 known wrong readings are refused, asked back or marked as unchecked. No right plan of the 44 development questions is refused. Each new check is proven by removing it and seeing a test fail |
| B | All audit events of a question carry one ID, and ordinary searches carry none. Every query event names its source files by ID, never by name (FR-13.1). A lost database gives 503 `database_unavailable` without any partial answer. A T10 failure has its own test |
| C | Every candidate has run the same held-out questions once. Results as counts per language, with memory and time. Tamil reviewed by a named person |
| D | One model chosen by you; model card; a recorded run with the network off and no outside connection |
| E | Same values in Tamil and English answers; no English remainder; reviewed by a Tamil speaker |

- **"Yesterday" and similar** are calculated by code from the date in Indian time, never by the model.
- **The clock of the computer can be wrong.** The searched dates are therefore always shown in words.
- **New tools from N2 change the prompt.** The chosen model must be tested again after N2 and N3. The final numbers for FR-15.11 come from that run.

## 9. T12: conversations and follow-up questions

### 9.1 Storage (T12a)

The present schema cannot store conversations. **Proposal, migration 0005, not applied:**

| Table | Content |
|---|---|
| `app.conversations` | Case, author, title, created, archived |
| `app.messages` | Conversation, case, position, question, understood search, checked answer with sources, outcome, model digest, prompt version, audit sequence numbers, time |

- **Access:** as for the case itself, enforced by row-level security. Administrators see nothing (FR-1.3).
- **Messages cannot be changed or deleted by the application.** Only title and archive mark can change.
- **Stored answers are history, not evidence.** The screen shows when an answer was given and whether its evidence was replaced since.
- **Not stored:** prompt and raw model reply.
- **Undo:** a new migration removes the two tables. That deletes conversations, so it needs a backup first and your explicit approval.
- **This also meets milestone check 11 (ENH-002).** T10's audit events must hand back their sequence number for that.

### 9.2 Follow-up questions (T12b)

"Now only incoming calls" changes one part of the last search. **Code keeps the last search and applies the change; the model only names the change.**

| Question | Result |
|---|---|
| Who did N contact most often? | New search |
| Now show only incoming calls | Same search, direction incoming |
| Limit it to the last seven days | Same, plus dates. "Last seven days" counts from today; if no call falls in it, the screen says so |
| Show the supporting records | Original lines of the last answer |
| Explain the result in Tamil | The same checked values with Tamil texts |

- The complete search is always shown in words, so an old filter cannot stay unnoticed.
- "That number" with two possible numbers: ask.
- Nothing is carried to another case or into a new conversation.
- FR-11.2 also wants summaries of long histories. Proposal: a summary built by code from stored questions and searches, not written by the model.

**Done when** every stated example works, 20 follow-up chains per language are measured, changed filters never leak, and an officer without access to the case gets 403.

## 10. T13: application and screens

**Nothing exists.** This is a first build, not a redesign.

### 10.1 Packages to approve

Electron, React, TypeScript, Vite and Tailwind as in Architecture v1.0; Vitest and Playwright for tests; electron-builder for the installer. Exact versions are looked up and shown to you before installation. No online fonts, icons or scripts: everything is in the package.

### 10.2 Parts

| Part | Screens | Notes |
|---|---|---|
| T13a | Window and process control, login, lock, dashboard, cases, evidence, import summary, search forms, original line | Milestone steps 1 to 8. The search forms work without a model |
| T13b | Chat, sources, limitations, questions back | Milestone steps 9 and 10 |
| T13c | Links, indicators, timeline, documents, users, audit, settings | After N2 to N5. Timeline is ENH-005 and waits for the milestone |

### 10.3 Rules for every screen

- **Tamil and English from the first screen.** All texts are in two language files. Adding Tamil later would mean touching every screen again.
- **Plain words.** No SQL, IDs, hashes or error codes in the main view. Hashes and line numbers under "Details".
- **The searched question is always visible in words** above the result.
- **"Checked against the evidence", never "proven".** Status has text and a symbol, not only a colour.
- **Evidence text is shown as plain text only**, never as HTML.
- **Safe window:** no Node functions in the page, an isolated bridge, a strict content policy, no navigation to other sites, launch token only in the main process.
- **Keyboard use, visible focus, enough contrast, text at 125 to 150 percent.**
- **Every screen has four planned states:** loading, empty, error, content.

### 10.4 Design

One small set of colours, type sizes and spacing, and about 15 shared components (button, field, table, dialogue, message, status label, page frame). The look: calm, dense enough for tables, one accent colour, no decorative animation. Before T13a I would show you three example screens (cases, evidence, chat), clearly marked as mock-ups, for your choice.

### 10.5 Best chances to stand out

1. One click from any number in an answer to the original line of the file.
2. The refusal as a feature: what was missing, and which record to request.
3. Correcting a misread question with one click instead of typing it again.
4. The same answer in Tamil and English beside each other.

**Done when** a person who does not know the project completes the path from login to report without help, and every refusal of the backend has a readable text in both languages.

## 11. T14: security and compliance

### 11.1 Findings today

No new security scan was run for this plan. This is the state of known points.

| # | Finding | Weight | Action |
|---|---|---|---|
| S1 | A misread question gives a checked answer to another question | High | Stage A |
| S2 | No commit and no second copy of the project | High | Decision 2 |
| S3 | No recorded offline run; nobody has yet measured that nothing leaves the computer | High | Stage D |
| S4 | Any program of the same Windows user can decrypt both database passwords, also the owner's | Medium | Documented limit; the owner password is not needed for daily work |
| S5 | PostgreSQL keeps running after a forced kill of the sidecar | Medium | T15a |
| S6 | Disk encryption not checked. Reading it needs administrator rights | Medium | Installation guide, OQ-13 |
| S7 | The separate process that opens PDF and Office files has a time limit but no memory limit | Medium | N1, before more formats are opened |
| S8 | Audit events of one question are not linked, query events do not name their files, and administrators cannot see or export the log | Medium | Stage B, N5 |
| S9 | Known weaknesses in the packages were not checked. A check needs internet, but no case data | Medium | T14, with your approval |
| S10 | FR-1.3 and FR-15.6 pull in different directions for administrators | Open | OQ-1 |
| S11 | First owner password is briefly in a file | Low | T15a |

Checked and in place: local access only, launch token and session, roles in the backend, row-level security, no owner fallback, read-only evidence, append-only audit log with hash chain, no case data in logs, evidence never sent to the model.

### 11.2 Work

1. Compliance report: 75 rows with the exact wording of the PDF, code location, test, result, gap.
2. Every route against every role, automatically from the list of routes.
3. Attacks on the finished whole: another case, forged citations, instructions inside questions and evidence, paths, links, damaged files, changed audit entries.
4. Search of all logs for planted markers.
5. Review by an independent agent with the `claude-security` plugin, and check of the packages.
6. The complete workflow with synthetic data and the network off.

**Done when** every mandatory row is met, or you have accepted it as a known gap, and no finding of high weight is open.

## 12. T15: packaging, performance, demonstration

**T15a comes early**, because packaging is the largest unknown. Three known problems:

- `file_types.py` starts Python with `sys.executable -c`. That does not work in a packaged program.
- psycopg is under LGPL-3.0. The package must allow the library to be replaced.
- `provision`, `migrate` and `create-admin` must run once before the first start. Something must do this on an officer's computer.

**T15b:**

| Part | Content |
|---|---|
| Performance | Start of application, database and model; import; queries; answers; documents; memory. Each with hardware and three runs |
| Reliability | Repeated starts, lost database, stopped model, killed sidecar, large folders and files |
| Installer | Clean Windows without developer tools, without internet. The model as a separate package |
| Demonstration | The 14 steps of the brief on one invented case. A recorded real run as a backup, labelled as a recording |
| Documents | Installation, user guide in Tamil and English, security, model card, troubleshooting, limits, release readiness |

**Done when** the installed application runs the demonstration three times in a row on the demo computer, once with the network off.

## 13. Additional features

"Now" means inside the order of section 7.

| # | Feature | For the officer | Requirement | Effort, risk | Tests | Decision |
|---|---|---|---|---|---|---|
| 1 | Timeline | Order of calls, sessions and payments | ENH-005 (FR-8.2, 8.3) | Small once N1 exists; time zones | Events equal source lines | **After the milestone** |
| 2 | Relationship picture | Overview of contacts | ENH-004 (FR-2.4) | Medium; suggests more than the data says | Every line opens its records | **Table now (N2), picture later** (D-ENH-4) |
| 3 | Explained contact patterns | Why something stands out | FR-8.4, 8.6 mandatory | Medium; must not sound like guilt | Planted and clean data | **Now, N2** |
| 4 | Way back to the original line | Trust, court | FR-5.5, 7.3 | Small, backend exists | Line equals file | **Now, T13a** |
| 5 | Contradictions | Two records that disagree | Beyond the PDF | T10 already finds them for calls; CAF against CDR is new | Planted conflicts | **Show what exists; rest later** |
| 6 | Case history | Who did what, when | FR-2.3 mandatory | Small; needs a limited view, because only administrators may read the audit log | No other case visible | **Now, T13c** |
| 7 | Stored conversations | Continue later | FR-11 mandatory | Migration | Restart, other user | **Now, T12** |
| 8 | Reports | Less writing | FR-12 mandatory | Medium; Tamil in PDF is a risk | Exact disclaimer, no gaps | **Now, N4** |
| 9 | Redacted reports | Safe sharing | ENH-009 | Medium; missed data is harmful | Planted personal data | **Later** (D-ENH-5) |
| 10 | Case bundle | Handover | ENH-008 | Medium; many files leave the program | Hashes | **Later** (D-ENH-5) |
| 11 | Replay | Repeat an analysis | ENH-010 | Medium | Changed input must differ | **Later** (D-ENH-5) |
| 12 | Search in records | Find a call without a model | FR-8.2 | Small, backend exists | Same as query tests | **Now, T13a** |
| 13 | "This answer is wrong" | Officer corrects us | Beyond the PDF; helps FR-15.11 | Small; stays on this computer, not used for training | Stored per case | **After T12b, if time remains** |
| 14 | Clear uncertainty | Knows what is missing | FR-7.4 | Small, limitations exist | Text for every code, both languages | **Now, T13b** |
| 15 | Health display | Knows why something does not work | Beyond the PDF | Small: `/health` and `/assistant/status` exist | Each failure shown | **Now, T13a, one line** |

## 14. Decisions

| # | Question | Recommendation |
|---|---|---|
| 1 | Approve this order, including the packages N1 to N5? | Yes |
| 2 | Make a first **local** commit, without any upload? | Yes, before stage A |
| 3 | Start stage A, the reading check? | Yes, first |
| 4 | Allow stage B to add to `audit.py`, `case_operations.py` and `errors.py`? | Yes |
| 5 | "Last week" is Monday to Sunday of the previous week; "at night" without hours is asked back? | Yes, until an officer says otherwise |
| 6 | Install the frontend packages (10.1)? | Decide after stage B, with exact versions |
| 7 | Download Gemma 4 E4B, 6.15 GB? | After stage A |
| 8 | Migration 0005 for conversations? | Decide at T12a, with the finished SQL file |
| 9 | Correct FR-5.3 in our matrix to the wording of the PDF? | Yes |
| 10 | Who reviews the Tamil? | Name a person now; it blocks C, E and T13 |

## 15. Tools, skills and agents

Checked on 23 Dec in this environment. **Nothing was installed or enabled.**

### 15.1 The requested tools

| Tool | Available | What it really does | Privacy and risk | Use |
|---|---|---|---|---|
| Superpowers | **Yes** | Workflows for plans, test-first work, debugging, review, checking before "done" | Runs a small script at session start | **Yes**, main workflow |
| gstack | **Yes**, 1.107 | Many workflows for planning, review, QA, security, release | Runs its own scripts. Usage data is off by default. "Outside reviews", which send project content to another AI service, are **on** by default | **No**; it doubles Superpowers. If ever used, switch outside reviews off first |
| ponytail | **No** | Tells the agent to write as little code as possible (from its GitHub page) | Page does not say what it sends | **No**; our rules already ask for this |
| claude-mem | **No** | Records the agent's work between sessions | Local service; sends tool activity to a model provider to shorten it; usage data on by default | **No**; the documents here and the existing memory are enough |
| Caveman | **Yes** | Makes replies very short | None found in the part used here. It shortens replies, not the material that is read | **No**; it would cost clarity |
| Context7 | **Yes** | Current documentation for libraries | Sees the search text. General library questions only, never project details | **Yes**, from T13. This replaces the earlier rule not to use it |
| Hooks | **Yes**, none set up for this project | Commands before or after a tool call | A wrong hook can block or change work | Two proposals below |
| Loops | **Yes** (`/loop`, timed wake-ups) | Repeats a task | Can run without end | **Not needed**; bounded rounds below |
| Subagents | **Yes** | See 15.2 | Work in the same folder | **Yes**, limited |
| Skill discovery | **Yes** | Lists and suggests skills | | When a stage needs it |

Sources for ponytail and claude-mem: their own pages on GitHub, read on 23 Dec.

- **About 70 plugins are enabled**, many for cloud services (AWS, Vercel, Supabase, MongoDB, Databricks and others). None may ever receive case data. Switching off the unused ones would make sessions leaner and mistakes less likely. This is your choice in the app's settings.
- **Useful for this project:** Superpowers, `claude-security`, Playwright, Context7, one or two design skills (`frontend-design`, `ui-ux-behaves`), `docx` and `pdf` skills for test documents.

### 15.2 Agents

No agent for "NLP" or "QA" exists by name. The ten roles are covered like this:

| Roles | Done by |
|---|---|
| Architect, coordination, integration | Main session |
| AI, NLP, backend, frontend | Main session, or a general agent with one clearly bounded task |
| Search in the code | `Explore` (read-only) |
| Plans | `Plan` (read-only) |
| Security | `claude-security` agents |
| UX, QA, performance, documentation | General agent that did not write the code, read-only |

- **One writer per file.** Two agents never change the same file, the schema or the same document.
- Agents get no passwords and do not start PostgreSQL.
- After stages A, B, T12, N1 to N5 and T13, an agent that did not write the code reviews it. The main session checks every finding.

### 15.3 Hooks (proposal)

| Hook | When | What |
|---|---|---|
| Guard | Before a file change or a command | Refuses changes to the official PDF, the 75 official rows and applied migrations, and refuses `git push` |
| Type check | After a change in the frontend | Only from T13a |

No formatter, linter or type checker is installed for Python. Adding one needs your approval and is not urgent. Hooks never commit, push, delete or touch the database.

### 15.4 Rounds of work

Plan, failing test, code, tests, review, correction, tests, documents, report. **At most three correction rounds per stage.** If a condition is still not met, I stop and report it. Every stage ends with a report and waits for you.

## 16. Tests and acceptance

`DATASET_AND_TESTING_STRATEGY.md` holds the strategy. Rules for every stage:

- The new test fails before the code exists. Existing tests still pass.
- The report names command, environment, passed, failed, skipped, duration.
- Important checks are also tested by removing them once.
- Synthetic data only. Held-out questions are never used for tuning.
- Nothing counts as offline, fast or correct in Tamil without a recorded run.

| Level | Today | To add |
|---|---|---|
| Backend | 354 tests | Parsers, indicators, conversations, documents |
| Frontend | None | Components, forms, errors, both languages, accessibility |
| Whole workflow | `check_sidecar.py` only | The 10 steps, automatically in the real window |
| AI | Script and 164 questions; placeholder model only | Candidates, follow-ups, attacks S01 to S12, final run |
| Performance | Import and queries | Application, model, documents |
| Requirement to test | One test names an official ID | Table in the compliance report |

## 17. Known issues

| # | Issue | Stage |
|---|---|---|
| K1 | Wrong readings (4.2) | A |
| K2 | Curly apostrophes and other characters switch off the check for invented days | A |
| K3 | No Excel import for CDR | N1 |
| K4 | Scan and import block the request | N1 |
| K5 | PostgreSQL survives a forced kill | T15a |
| K6 | The test groups disturb each other when run side by side | B |
| K7 | A lost database connection gives a general error 500 | B |
| K8 | Audit events of queries do not name the source files | B |
| K9 | Outdated statements: `PROJECT_CHARTER.md` ("No application code has been written"), `DATASET_AND_TESTING_STRATEGY.md` section 8 ("No code exists"), `FIVE_WEEK_DEVELOPMENT_ROADMAP.md` (team of three) | Next document update |

## 18. Risks

| Risk | Effect | Answer |
|---|---|---|
| No Tamil speaker | No honest statement about Tamil; FR-7.2 and FR-15.3 open | Name a person now (decision 10) |
| No candidate is good enough in Tamil | As above | Search forms with Tamil labels; report honestly |
| Packaging fails | No installation on the demo computer | T15a early; otherwise a documented manual setup |
| Real files look different | Imports fail in practice | Ask for sample layouts; clear reasons for rejected lines |
| Too much for five weeks | Mandatory parts missing | Order and cut list in section 7 |
| Demo computer has no strong graphics card | Slow answers | Settle OQ-3; have the smallest candidate ready |
| Tamil in PDF is displayed wrongly | FR-12.4 not met | Test at the start of N4 |

## 19. Documents

| Requested | Decision |
|---|---|
| `MASTER_PROJECT_EXECUTION_PLAN.md` | This document. Updated after every stage |
| `PROJECT_STATUS.md` | Sections 2, 3 and 6 here. A second status file would soon contradict this one |
| `REQUIREMENT_TRACEABILITY.md` | Exists as `REQUIREMENT_TRACEABILITY_MATRIX.md` |
| `KNOWN_ISSUES.md` | Section 17, until the list grows |
| `TESTING_AND_ACCEPTANCE.md` | Exists as `DATASET_AND_TESTING_STRATEGY.md`, with section 16 |
| `RELEASE_READINESS.md` | New in T15b |
| `T11_ORCHESTRATION_ARCHITECTURE.md`, `LOCAL_LLM_COMPARISON.md` | Exist and stay valid |

## 20. Next task

**T11 stage A, the reading check.** It needs no model, download, package or database change. New file `app/assistant/reading.py`; changes in `tools.py`, `planner.py`, `models.py`, `service.py`, `wording.py` and the tests. T9 and T10 stay unchanged. It starts only after your approval.
