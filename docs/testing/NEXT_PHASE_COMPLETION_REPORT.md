# NIRIKSHA: report of the phase "accuracy and interface"

23 December 2026. Brief: "NIRIKSHA — Next Development Phase".

**Result:** the interface is improved and tested. The faults of the AI are explained, and three of them were repaired afterwards (section 17). **No model has passed.** Sections 1 to 16 describe the state before the repairs.

## 1. State at the beginning

- Git: branch `main`, no commit, no remote, all project files untracked. The same now. Nothing was committed or pushed.
- The new name was complete in everything a user sees. The old name "TN Investigation" remains on purpose in the data folder (`%APPDATA%`, `%LOCALAPPDATA%`), in old plans, and in the name of the project folder.
- Backup `tmp/before-rename-2026-12-23.zip`: opened and checked, 369 files, no damage.
- The three tests with the real Ollama, open since the change of the name: passed.
- Rename of the project folder: postponed. Installer: **not built, not checked**.

## 2. Screens examined

All 21 screen files and all components in `desktop/src/renderer`, with 72 pictures, before any change: `docs/ui/UX_AUDIT.md`.

## 3. Baseline of the AI

Reproduced from the raw files: 95, 97 and 87 of 120, times and points identical. The held-out questions were not asked again. Six remarks, none changes a score: `docs/testing/BASELINE_PRESERVATION.md`.

## 4. Kinds of faults and causes

A new set of 144 answers per model showed them one by one: Gemma 114 right, Qwen 9B 102, Qwen 4B 98. **These are not accuracy figures.**

1. The instruction never mentions SMS: 10 of Gemma's 30 faults.
2. Who called whom is not read in everyday Tamil: 8.
3. The wrong one of two similar searches: 8.
4. A bug: the Tamil word for "import" contains "noon": 1.
5. Romanised Tamil misunderstood: 3.

Details: `docs/ai/AI_ACCURACY_ERROR_ANALYSIS.md`.

## 5. New benchmark

D1 for development: 36 questions in 4 forms, written, frozen, compared with the held-out questions by a test. V1 for validation: designed only. An officer and a Tamil speaker must write it: `docs/testing/NEW_BENCHMARK_DESIGN.md`.

## 6. Problems of the interface

21 found, 6 of them serious. The worst: no search in long lists of files, an old "Connected" when the backend hangs, the important things of a case below a long table, and a question box that covered half of a small window.

## 7. Decisions

- Refine, not replace. Navy frame in both themes, light work area, one accent.
- No new library, no dark-only design, no number tiles.
- `docs/ui/DESIGN_SYSTEM.md`

## 8. Screens

| Screen | Change |
|---|---|
| Menu, status bar | Navy frame, clear current page, services in one place |
| Dashboard | Who is logged in, New case, evidence of the latest case, system status |
| Case overview | "At a glance" and next steps first, files after them |
| Evidence | Search, sorting, pages, SHA-256 in the list |
| Ask | Files, results and checked statements behind each answer; smaller question box; immediate stop |
| Leads | Form folds away; rule and next check side by side |
| Settings | State of the system first |
| Others (timeline, numbers, search, documents, users, log, scan) | New frame and components only |

Pictures: `docs/ui/BEFORE_AFTER.png`.

## 9. Movement and live states

Short movements only, off if Windows asks for it. **Every live display is tied to an answer of the backend**; the table is in `docs/ui/MOTION_AND_INTERACTION_GUIDE.md`. No invented percentage and no invented step.

## 10. Accessibility

Contrast, names, headings, focus and motion are checked by tests. No person has tested it with a screen reader: `docs/ui/ACCESSIBILITY_REVIEW.md`.

## 11. Security and privacy

- No change to rights, routes, database, evidence, Electron identity or data folders.
- During the whole demonstration all connections stayed on 127.0.0.1 (229 looks).
- Evidence is still shown as text only; the rule against HTML in the code is active.
- Behind the lock, the window asks for nothing.
- All AI runs were local and used invented questions.
- The attack tests of the models were not repeated. The 12 attack answers per model in D1: none was followed.

## 12. Files

| Files | Why |
|---|---|
| `desktop/src/renderer/`: `styles.css`, `app/`, `components/`, `lib/`, 8 screens, both languages | The interface |
| `desktop/tests/`, `playwright.config.ts` | New tests, run side by side |
| `backend/scripts/compare_models.py` | Can read a second set of questions |
| `backend/tests/test_model_comparison.py` | Tests for D1 |
| `backend/evaluation/questions_d1.json`, 3 files in `results/`, 2 in `trials/` | New set and raw results |
| `docs/`: 11 documents of this phase, review sheet for D1, picture | Documentation |
| `docs/ai/LLM_MODEL_EVALUATION.md`, `docs/model/MODEL_CARD.md` | One sentence corrected, numbers unchanged |
| `docs/README.md`, `docs/FINAL_PROJECT_STATUS.md` | Links, new test numbers |

`backend/app/` was not changed in this phase.

## 13. Tests

574 backend tests, 111 small and 34 window tests, 4 tests with the real programs: all passed. `docs/testing/FRONTEND_REDESIGN_TEST_REPORT.md`

## 14. Known faults and postponed work

- The AI faults in section 4.
- The list of evidence shows about 4 files at 1280×720 instead of 7, because each row now carries its origin and SHA-256.
- New Tamil texts are not reviewed.
- Interrupted imports start again from the beginning (old gap).
- A question that needs two searches is not supported.

## 15. Needs your approval

| What | Why it was not done |
|---|---|
| Repairs P5, P2 and P1 of the AI | They change how questions are understood |
| Marking a lead as checked or not relevant | New table, route and log entry |
| Single steps while the program starts | New messages from the backend |
| First Git commit | You said "Not yet" |
| Rename of the project folder, new installer | Separate tasks |

## 16. Next, in this order

1. **Abstract, due Sunday 27 December.** Format and word limit are still unknown.
2. First Git commit, or a copy of the folder on a USB drive.
3. AI repairs P5, P2, P1, one at a time, measured on D1.
4. Find the Tamil speaker (questions, screen texts) and the officer (V1).
5. A run with the network switched off, about 10 minutes.
6. Open requirements: 7 not fully tested, 9 partly done. Most depend on 3 to 5, on a lawyer, or on a signed package: `docs/requirements/REQUIREMENT_TRACEABILITY_MATRIX.md`.

## 17. Addition: three controlled AI repairs

23 December 2026, night. Brief: "NIRIKSHA — Controlled AI Reliability Repairs". Git as before: no commit, nothing staged, no remote.

| Repair | Right in D1, of 144 | Wrong searches | Older set, of 44 |
|---|---|---|---|
| Before | 114 | 13 | 44 |
| 1: "noon" inside the Tamil word for import | 115 | 13 | 44 |
| 2: contact between two numbers | 118 | 13 | 44 |
| 3: SMS questions | 128 | 13 | 44 |

**These are questions that we know. They show that the faults are gone, not how good the AI is on new questions.**

| Point | Result |
|---|---|
| Files changed in the program | `backend/app/assistant/`: `reading.py`, `planner.py`, `tools.py` |
| Database, model choice, settings, window | Not changed |
| SMS | Supported: who, to whom, when, direction. Not supported: the text. Proof in `docs/ai/AI_ACCURACY_IMPROVEMENT_PLAN.md`, section 7 |
| Backend tests | 596, 0 failed, 5 skipped. The 5 need the real programs and passed separately. **In the run before, one failed:** `test_create_admin_command_asks_for_the_password_and_checks_it`. Another test module had created its database at the same moment, and the check of the database rights noticed it. A fault of running tests side by side, not of the program; not repaired here |
| Window | 111 small tests, 34 paths and screens, types and style: all passed |
| Real window with Gemma | Passed. 180 looks at the connections during the whole run, only 127.0.0.1. **A run with the network off is still open** |
| Attacks | Repeated with P4: nothing got through with any of the three models |
| Held-out questions and results | Not asked, not changed, fingerprints equal |
| Gemma 4 E4B | Still the provisional model, "Not passed yet" |
| Both Qwen models | Kept. 113 and 106 of 144 (before: 102 and 98) |

Tables for every model and language: `docs/ai/AI_ACCURACY_ERROR_ANALYSIS.md`, section 8.

**Next for the AI:** P4 (who called whom in everyday Tamil) with a Tamil speaker, then freeze, then the new validation set V1.

## 18. Addition: the remaining AI repairs and GitHub readiness

24 December 2026. Brief: "NIRIKSHA — Remaining AI Repairs and GitHub Readiness". Git as before: branch `main`, no commit, nothing staged, no remote.

| Repair | Gemma in D1, of 144 | Wrong searches | Older set, of 44 |
|---|---|---|---|
| Before | 128 | 13 | 44 |
| A: who called whom | 137 | 4 | 44 |
| B: count or list, roles of two numbers | 142 | 0 | 44 |
| C: romanised Tamil | 144 | 0 | 44 |

After all three: Qwen 9B 130 (before 113), Qwen 4B 124 (before 106). **On 120 new blind questions: Gemma 101, Qwen 4B 83, Qwen 9B 71. No model passed.**

| Point | Result |
|---|---|
| Files changed in the program | `backend/app/assistant/`: `direction.py` (new), `reading.py`, `planner.py`, `tools.py`, `follow_up.py`, `records.py`, `wording.py`; `desktop/src/renderer/i18n/en.ts`, `ta.ts` (one new text) |
| Evaluation | `compare_models.py` saves fingerprints; `evaluation_tables.py` no longer mixes two sets; new blind set P1 |
| Instruction, settings, model choice, database, rights | Not changed |
| Backend tests without a database | 636 tests: 367 can run, 366 passed (3 of them with the real Ollama). **1 failed:** `test_password_is_not_sent_to_a_server_that_asks_for_it_in_clear_text`, because it needs the blocked driver |
| **Backend tests with the database** | **269 not run. Blocked by Windows Smart App Control**, see below. The last full run was on 23 December, before these repairs |
| Window | 111 small tests, 34 paths and screens, types and style: all passed |
| Real window with Gemma | **Not run**, same reason. The last run was on 23 December |
| Hostile prompts | 19 for each of the three models: 16 stopped, 3 are harmless questions with a normal search. Nothing got through. Instructions hidden inside evidence were not tested again, because that test needs the database; evidence text is still never sent to the model |
| Connections | The programs of the model measurement: 36 looks in 40 seconds, only 127.0.0.1 |
| Network switched off | **Not done.** It would also cut off the assistant that does the work. You can do it in 10 minutes |
| Held-out questions E1 | Not asked, fingerprints equal |

**The blocked driver.** Since 24 December, 12:54, Windows blocks `psycopg_binary\_psycopg.cp312-win_amd64.pyd`. The file is unchanged but not signed. NIRIKSHA cannot start until this is solved. The protection was not switched off. For the tests above and for the models, an empty stand-in replaced the driver, outside the project. Proposal: the official Python mode of psycopg with `pgsql\bin\libpq.dll`, which is in the project and signed by EnterpriseDB. *(Approved and done on 26 December, section 19.)*

**A mistake during this work.** `scripts/run_tests.py` switches the database tests on by itself. It was started once from the shell of the assistant and started PostgreSQL with the real data folder for one minute (13:28:27 to 13:29:30). With the stand-in, no test could reach a database. The server was shut down normally, and no database was added or removed.

**Tools used.** Four read-only subagents (language, T9/T10, benchmark, security and GitHub), one more that wrote P1 without seeing the project. Skills: systematic debugging, test-driven development. No plugin or MCP service received project data. **Hooks: none existed and none were added.** The checks that matter here take minutes or need the graphics card, so they would disturb every edit; the quick ones run in the test commands.

## 19. Addition: database driver and safe database tests

> **Older than `docs/testing/MILESTONE_REPORT.md`.** Later the same day the database tests, the demonstration and the full start ran and passed, and the cause of the loading failures was found and repaired.

26 December 2026. Brief: "NIRIKSHA — PostgreSQL Driver Recovery and Application Validation". Git as before: no commit, nothing staged, no remote. **No database server was started and the real database was not touched.**

### The driver

| Check | Result |
|---|---|
| Smart App Control | Off. The unsigned driver loads again **only because of that** |
| `psycopg_binary` | 4 files, none signed |
| `pgsql\bin\libpq.dll` | 18.7, 64 bit, valid signature of EnterpriseDB; the server is also 18.7 |
| Python | 3.12.10, 64 bit |
| Risk found | Another `libpq.dll`, of a PHP installation, comes first in the search path of this computer. The normal setting of psycopg would have loaded it |

| Changed | How |
|---|---|
| `backend/app/db/driver.py` (new), `backend/app/__init__.py` | Before psycopg loads: use its official Python mode and this one `libpq.dll` |
| `backend/app/db/paths.py` | Without that file the program does not start |
| `requirements.txt`, `requirements.lock` | `psycopg-binary` removed. It is still installed, but not used |
| `backend/packaging/tn-sidecar.spec` | The unsigned driver is left out. **The package was not built again** |
| Tests | `test_database_driver.py` (6). `test_setup.py`: its pretend program folder now also holds `libpq.dll` |

Proof: the program loads `python`, version 180007, from `pgsql\bin\libpq.dll`. **Cost:** preparing 100,000 rows takes 0.83 s instead of 0.31 s. The effect on a real import is not measured yet.

### Database tests

Until now the tests started the real server with its owner account and used throwaway databases inside it. Now `backend/scripts/test_cluster.py` makes a separate server in a temporary folder with its own passwords, and the tests refuse to run anywhere else. **This procedure was checked without a server, but has not run yet.**

### AI

Rules for missing numbers and dates: `docs/ai/AI_ACCURACY_IMPROVEMENT_PLAN.md`, section 9. Gemma on known questions: 83 instead of 54 of 92, wrong searches 0 instead of 25. **No model passed.** Tamil review and questions from an officer: still missing.

### Tests

| Tests | Result |
|---|---|
| Backend without a database | 383 tests in 29 modules: 380 passed, 3 need the real Ollama |
| Real Ollama, the 3 tests | **Unstable: failed in 3 of 10 runs.** One of them, `test_the_real_runtime_passes_every_check_and_leaves_nothing_behind`, ended with `MODEL_LOAD_FAILED`. It failed in runs 1, 2 and 4 and passed in run 3 and in runs 5 to 10. The error text of Ollama could not be caught, because it did not fail again while being recorded. Probable cause, not proven: too little memory. With the model loaded, Windows had 1.1 GB left; the browser alone used 7.7 GB. The last run had more free memory and took 43 s instead of 95 s |
| Hostile questions, Gemma | 19: 16 stopped, 3 harmless searches |
| **Backend with a database** | **269 not run: waiting for approval** |
| **T9, T10, T11 with a database, case isolation, import with SHA-256** | **Not run: part of the 269** |
| **Real window with Gemma** | **Not run** |
| **Network switched off** | **Not done.** Checklist: `docs/testing/OFFLINE_CHECK.md` |
| Window: 111 small tests, 34 paths | Not repeated, nothing changed there. Last passed on 24 December |

### Risks

- **Memory during the demonstration.** Close the browser and other large programs before.
- If Smart App Control is switched on again, it may block other unsigned files of Python packages. The database driver is no longer one of them.
- **The database port 55432 is in the range that Windows gives to any program at random (49152 to 65535).** If another program has it at that moment, NIRIKSHA cannot start its database. During the tests today a short local connection on this port was seen while no database was running; the log and control file of the real database are unchanged since 24 December, so it was most probably such a random use. Not changed, because the port belongs to the existing database settings and needs your decision. If it happens: close NIRIKSHA and start it again.
- The rules know the Tamil spellings we thought of. Nobody has reviewed them.

### GitHub

Nothing changed: ready for a private repository after your decisions about the licence, the e-mail in commits, and the held-out questions. **There is still no commit, so a mistake cannot be undone.**
