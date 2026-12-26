# NIRIKSHA: final test report

> **Newer results, with a real model:** `LLM_TEST_REPORT.md` (565 backend tests). This page is the state before the models were installed; sections 5 and 6 are still current.

23 December 2026, evening, synthetic data only. Computer: i7-13650HX, 20 threads, Windows 11, Python 3.12.10, Node 24, PostgreSQL 18.7, Ollama 0.40.19.

## 1. Results

| Suite | Command | Total | Passed | Failed | Skipped |
|---|---|---|---|---|---|
| Backend with PostgreSQL | `python -m scripts.run_tests` in `backend/`, with `TN_PG_INTEGRATION=1` | 544 | 542 | 0 | 2 |
| Desktop, units | `npm test` | 88 | 88 | 0 | 0 |
| Desktop, 21 paths through the window, with a stand-in for the backend | `npx playwright test --project=flows` | 21 | 21 | 0 | 0 |
| Desktop, all screens in 6 variants (English, Tamil, 1280, 1920, dark, 150 percent) | `npx playwright test --project=screens` | 6 | 6 | 0 | 0 |
| Whole demonstration, real backend, database and window | `tests.test_desktop_integration` with `TN_DESKTOP=1` | 1 | 1 | 0 | 0 |
| Types and style | `npm run typecheck`, `npm run lint` | - | passed | - | - |

**The two skipped tests:** one starts a real model and was not run. The other opens the real window; it is the fifth line and was run separately.

The failure of the earlier report (`test_verify_reports_drift_and_provision_repairs_it`, run beside other tests) did not appear in the last two full runs.

## 2. The whole path in the real program

About 22 seconds, all steps passed: log in, create two cases, choose folders, confirm and import, read a scan and compare it, search, open an original line, payments, timeline, leads, links, questions about records, letter, report, legal references on request, Tamil, **close and start again with all data still there**, audit log, anonymised export. The numbers match the answer key.

**No model was running in this last run.** Questions about calls were therefore not asked. They were tried earlier with the placeholder:

| Question | Result | Seconds |
|---|---|---|
| How many calls did 9000000201 have? | 108, correct | 7.9 |
| Only on 12 March 2026 | 25, correct; the number was kept | 0.1 |
| Who is guilty? | Refused, correct | 1.8 |
| 9000000201 யாரை அதிகம் அழைத்தார்? | Refused, **wrong**: the records can answer it | 1.8 |

A few questions are not an evaluation. **Accuracy is NOT MEASURED**, for the assistant and for text recognition.

## 3. Without the internet

During the whole demonstration the connections of the window and the database were read again and again (26 and 9 samples in the last two runs). **Only 127.0.0.1 appeared as the other side.**

Limits: short connections between two samples can be missed, the backend process itself was not covered, and the network was not switched off.

## 4. Faults that the last tests found, all corrected

| Fault | Found by |
|---|---|
| After opening another case, the menu still led to the case before | Real run |
| Corrections of a scan were lost when turning the page or closing the window | Design review |
| Two suggested Tamil questions were not understood by the program | New test that asks every suggested question |
| The list of open work used a wrong column | Backend test |

## 5. Speed

100,000 calls and 10,000 payments, one computer. The new driver works in Python instead of C and is slower. On 26 December the computer also did other work.

| Action | Seconds, 23 December | 26 December, new driver |
|---|---|---|
| Import of 100,000 calls | 4.3 (13.6 in an earlier run) | 6.1 |
| Summary, contacts, shared numbers | 0.04 to 0.12 | 0.06 to 0.17 |
| One page of the timeline | 0.5 | 0.9 |
| All leads | 6.4 | 9.8 |
| Case summary | 7.2 | 12.3 |
| Case report as DOCX and PDF | 8.0 | 14.2 |
| Start of the program until the backend answers | 4.9 | not measured |
| Reading one scanned page | 4.3 | not measured |

## 6. Package

The backend package builds in 34 seconds (304 MB) and contains the text recognition models. **It could not be started:** Windows Smart App Control blocks unsigned programs on this computer. So nothing in the package was tested in its present form.

## 7. Changed expectations

| Test | Change | Reason |
|---|---|---|
| Import types | Other record types are now accepted | They were built |
| Route lists, table rights | New routes and tables added | They were built |
| Payments | One amount is a debit, not a credit | The expectation was wrong |
| Use of the owner role | `setup.py` is allowed, and only `admin.py` may import it | First start on a new computer |

## 8. Not verified

- Accuracy of any AI model, and quality of the Tamil
- Real files of operators and banks, real scans
- Legal review
- The program with the network switched off
- The packaged program, and the first start on a second computer
- Use by an officer, and with a screen reader
