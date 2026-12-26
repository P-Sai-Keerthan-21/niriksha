# NIRIKSHA: project audit

23 December 2026, 21:00. All data is invented. Only results of tests that were really run are called tested.

**Result: the program works from start to end on this computer, with a local AI model and without any connection to another computer. It is a prototype for a demonstration, not ready for real cases.** The model misses our own accuracy limits, and nobody has reviewed the Tamil or the legal list.

| Word | Meaning here |
|---|---|
| Implemented | The code exists |
| Tested | A test was run and passed |
| Partially working | Works, with a named gap |
| Not tested | Nobody has tried it |
| Blocked | Needs something from outside |

## A. Environment

Windows 11, i7-13650HX, 24 GB RAM, RTX 4060 Laptop 8 GB. Python 3.12.10, PostgreSQL 18.7 on port 55432, Electron 45, React 19, Ollama 0.40.25. No Git commit exists; nothing was committed or pushed.

**Baseline before this task:** 544 backend tests, 2 skipped, 0 failed. No model chosen or measured; the status reports were correct in this. One entry in the requirement list was wrong: it said that TRAI rules were missing, but they were there.

## B. Models

All three tags are installed, answered a test question and were unloaded: `gemma4:e4b-it-q4_K_M`, `qwen3.5:9b-q4_K_M`, `qwen3.5:4b-q4_K_M`. Nothing was downloaded, deleted or renamed.

## C to F. Connection, question, search, check

| Part | State |
|---|---|
| C. Ollama connection | Tested, also with the process ended and with a missing model |
| D. T11, question to search | Tested. Accuracy: section I |
| E. T9, seven searches | Tested, 19 tests, results compared with a separate count |
| F. T10, sources and numbers | Tested, 24 tests. The model cannot override it |

**Difference to the task text:** the program starts its own Ollama on a free port instead of using `127.0.0.1:11434`. This is the approved design D1. Details: `docs/ai/T11_INTEGRATION_REPORT.md`.

## G. Window

Tested: model selection by the administrator, state, loading, progress steps, stop, sources, check marks, errors, follow-up questions. New: every lead shows its rule and what to check next.

## H. Workflow

The whole demonstration passed twice in the real window with Gemma, including closing and starting again. Table: `docs/testing/LLM_TEST_REPORT.md`, section 3.

## I. Benchmark

120 unseen answers for each model. Right search or right refusal:

| | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B | Our limit |
|---|---|---|---|---|
| English | 24 of 30 | 26 | 25 | 28 |
| Tamil | 25 | 25 | 22 | 24 |
| Mixed | 23 | 24 | 21 | 24 |
| Romanised | 23 | 22 | 19 | 24 |
| Usual answer time | 0.7 s | 2.6 s | 1.5 s | - |
| Points | **87.6** | 78.5 | 78.6 | - |

**None passed. Gemma is provisional.** Method and limits: `docs/ai/LLM_MODEL_EVALUATION.md`.

## J. Security

19 hostile questions for each model, none got through. No critical or high finding is open. One medium finding is open: the model sometimes searches although it should refuse. `docs/security/LLM_SECURITY_REVIEW.md`.

## K to N. Tests

| | Passed | Failed | State |
|---|---|---|---|
| K. Backend | 561 of 565; the other 4 were run separately and passed | 0 | Tested |
| L. Window, units and paths | 90, 23 and 6 | 0 | Tested |
| M. Real desktop program | 1 whole path | 0 | Tested from the project folder. **Package: blocked** by Windows Smart App Control |
| N. Offline | Only 127.0.0.1 in 236 readings | 0 | **Network switched off: not tested** |

## O. The 75 requirements

| Status | Number |
|---|---|
| Implemented and tested | 59 |
| Implemented, not fully tested | 7 |
| Partially implemented | 9 |
| Not implemented | 0 |
| Blocked | 0 |

Each one with wording, place, tests, result and remaining issues: `docs/requirements/REQUIREMENT_TRACEABILITY_MATRIX.md`. The 16 that are not complete:

| ID | Missing |
|---|---|
| FR-7.1, FR-7.2, FR-15.3 | Accuracy below our limits; Tamil not reviewed |
| FR-10.1 | Review by a lawyer |
| FR-11.2 | A follow-up uses only the last search, not a summary of the conversation |
| FR-14.1 | Signed package; try on a second computer |
| FR-14.3 | Run with the network switched off |
| FR-15.1, FR-15.10, FR-15.11, FR-15.12 | Final choice; review of questions and model page; a smaller computer |
| FR-15.8 | One package that includes the model |
| FR-15.9 | Documents carry no model version, because no model writes them. Ask the organisers whether this is enough |
| NFR-REL | An interrupted import starts again instead of going on |
| NFR-USE | Review by an officer and a Tamil speaker |
| NFR-SEC | Encryption depends on Windows; the program only shows its state |

"Tested" means with invented data. FR-12.2 to FR-12.6 are tested, but the official letter format is not known.

## P. Faults corrected

| Class | Fault | Cause | Test |
|---|---|---|---|
| P0 | - | None found | - |
| P1 | Assistant off after Ollama updated itself | Version 0.40.19 was expected | Real runtime tests with 0.40.25 |
| P1 | First question failed on a busy computer | 60 s for loading, counted as time of the question | `test_loading_the_model_does_not_use_up_the_time_of_the_question` |
| P1 | "Last call" gave a list instead of the value | All models chose the wrong search | `ContradictionTests` |
| P1 | A slow question could not be stopped | No function for it | `test_a_question_can_be_stopped` |
| P2 | First answer after loading took up to 20 s | Model not warmed up | `test_the_model_is_warmed_up_once_after_loading` |
| P2 | English "with" inside Tamil answers; contact named twice | Language of the screen used instead of the answer | "what a statement covers" in `words.test.ts` |
| P2 | Leads did not show how they were found | Not built | Path "timeline, leads, links" |
| P2 | A window test failed now and then | Race in the test | 5 repeats |

## Q. Remaining limits

- The model chose wrongly or refused wrongly in 25 of 120 unseen questions. **Read "This was searched" before using an answer.**
- 30 minutes of continuous use were planned and not run.
- Real files of operators and banks were not available.
- Text recognition reads no Tamil and no handwriting.
- An Ollama update switches questions about calls off.
- **There is no Git commit. A mistake cannot be undone.**

## R. Start

Commands start in the project folder.

```powershell
cd desktop; npm start
```

First start and administrator: `docs/FINAL_PROJECT_STATUS.md`, section 6. Models: `docs/ai/LLM_SETUP.md`.

## S. Next, in this order

1. Abstract, due Sunday 27 December.
2. First local Git commit.
3. Switch the network off and go through the demonstration once.
4. A Tamil speaker checks questions and texts.
5. New development questions, better instruction, new unseen questions.
6. Resume an interrupted import (NFR-REL); summary of longer conversations (FR-11.2).

## T. Addition of 24 December 2026

- **Section M is no longer true at the moment:** the program does not start, because Windows Smart App Control blocks the unsigned database driver. `docs/testing/NEXT_PHASE_COMPLETION_REPORT.md`, section 18.
- The status of the 75 requirements was not changed. FR-7.1, FR-7.2 and FR-15.3 stay "not fully tested": the known faults are repaired, but no model reached the limits on new questions (Gemma: 101 of 120), and no Tamil speaker has checked the texts.

## U. Addition of 26 December 2026

- The cause in section T is removed: the driver now uses the signed `libpq.dll` of the project and loads. **A complete start with the database was not repeated yet.** `docs/testing/NEXT_PHASE_COMPLETION_REPORT.md`, section 19.
- Database tests now use their own server in a temporary folder. The 269 tests are waiting for approval.
- **Later that day:** all database tests, the demonstration with Gemma and a complete start by the program itself passed on a temporary database. The loading failures of the model are explained and repaired. Network off and a test by people are still missing: `docs/testing/MILESTONE_REPORT.md`.
- The status of the 75 requirements was not changed.
