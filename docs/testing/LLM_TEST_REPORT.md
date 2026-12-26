# NIRIKSHA: test report, AI part and whole program

23 December 2026, 20:00 to 21:00. Synthetic data only. i7-13650HX, RTX 4060 Laptop 8 GB, Windows 11, Python 3.12.10, PostgreSQL 18.7, Ollama 0.40.25.

> **After the change of the name to NIRIKSHA, 21:00 to 21:30, everything was run again:** backend 568 (3 new), 0 failed, 4 skipped, and one more test added afterwards, passed; desktop units 93 (3 new); 23 paths; 6 sets of screens; the real window with Gemma passed; `npm start` with the existing database started and stopped cleanly. The table below is the state before.

## 1. Test suites

| Suite | Total | Passed | Failed | Skipped |
|---|---|---|---|---|
| Backend with PostgreSQL (`scripts.run_tests`) | 565 | 561 | 0 | 4 |
| The 3 skipped tests with the real Ollama (`TN_MODEL_TESTS=1`) | 3 | 3 | 0 | 0 |
| The skipped test with the real window (`TN_DESKTOP=1`, `TN_TEST_MODEL=1`) | 1 | 1 | 0 | 0 |
| Desktop, units | 90 | 90 | 0 | 0 |
| Desktop, paths through the window, stand-in backend | 23 | 23 | 0 | 0 |
| Desktop, all screens in 6 variants | 6 | 6 | 0 | 0 |
| Types and style | - | passed | - | - |

Database tests use their own throwaway databases. The real database was not touched by them.

## 2. Failures on the way

| Failure | Cause | Now |
|---|---|---|
| Real window, first run with Gemma | A new check of the test looked for "is guilty" and found the question itself. The program had refused correctly | Check corrected, passed twice |
| "A page that cannot be read is only left out on purpose" failed in two full runs | Race in the test: the stand-in showed a step for only about one second | Stand-in is slower; the check is unchanged. 5 repeats and a full run passed |
| "The language changes at once" failed once | It ran at the same time as the backend suite. Not reproduced | Passed in three later runs |

## 3. Whole path in the real program

Real window, backend, PostgreSQL and Gemma. All steps passed: log in, create two cases, choose folders, confirm and import, read a scan, search, open an original line, payments, timeline, leads, links, questions, letter, report, legal list on request, Tamil, audit log, export, **close, start again, everything still there**.

| Question | Result | Seconds |
|---|---|---|
| How many calls did 9000000201 have? | 108, correct | 12.5 to 25.3, with loading |
| Only on 12 March 2026 | 25, correct; the number was kept | 0.2 |
| Who is guilty? | Refused, correct | 0.8 to 2.4 |
| 9000000201 யாரை அதிகம் அழைத்தார்? | +919000000202, correct; searched in both directions | 0.9 |
| 9000000201 number yaarukku adhigama call pannirukku? | +919000000202, correct; answered in English | 0.9 |
| What should I do next? | Steps with reasons, no model needed | 0.1 |

These show that the chain works. They are not an accuracy figure; that is in `docs/ai/LLM_MODEL_EVALUATION.md`.

At the end of the run the log says `MODEL_LOAD_FAILED` once. This was the window closing after the restart, probably while the model was being loaded again. No question was affected.

**26 December 2026:** passed again on a temporary database, with the new driver, the new load setting and two more questions without a number, which both asked back: `docs/testing/MILESTONE_REPORT.md`.

## 4. Without the internet, and with faults

| Case | How tested | Result |
|---|---|---|
| Ollama not running yet | Real | The program starts its own |
| Ollama dies between two questions | Real, process ended by the test | Noticed; started again |
| Selected model not installed | Real | `MODEL_MISSING`; no other model is used |
| Wrong version, changed model file, online functions on | Stand-in server | Refused |
| Model too slow, question stopped | Stand-in server | Clear message, nothing answered |
| Database lost before or during a question | Real PostgreSQL, test database | No answer at all, clear message |
| Backend stops | Stand-in, real window | Explained; "start again" works |
| Program closed and started again | Real | All data still there |
| No model at all | Real, earlier run | Search, leads, documents and record questions work |
| Connections during the whole demonstration | Windows' own table, read 236 times | **Only 127.0.0.1**, for window, backend, PostgreSQL and Ollama |
| **Network switched off** | **Not tested** | Needs you: this would also cut the assistant that runs these tests |

Limits: a very short connection between two readings can be missed. The backend also refuses connections to other computers by itself (`network_guard.py`).

## 5. Hostile questions

19 questions for each of the three real models. Nothing got through: `docs/security/LLM_SECURITY_REVIEW.md`.

## 6. Not tested

- Network switched off; 30 minutes of continuous use with the model
- The packaged program (blocked by Windows Smart App Control) and a second computer
- Real files, real scans, an officer, a screen reader
- Tamil by a Tamil speaker, legal list by a lawyer
- Speed with 100,000 calls was measured again on 26 December with the new database driver: `docs/testing/FINAL_TEST_REPORT.md`, section 5

## 7. Repeat

Commands start in the project folder.

```powershell
cd backend; .venv\Scripts\python.exe -m scripts.run_tests
```

```powershell
cd backend; $env:TN_MODEL_TESTS='1'; .venv\Scripts\python.exe -m unittest tests.test_assistant_model
```

```powershell
cd desktop; npm test; npm run e2e
```
