# NIRIKSHA: test strategy

The plan for test data and measures is in `docs/planning/DATASET_AND_TESTING_STRATEGY.md`. This page says how the tests are organised now. Results are in `FINAL_TEST_REPORT.md`.

| Level | Where | What it covers |
|---|---|---|
| Unit | `backend/tests/test_*.py` without `integration` | Parsers, reading of questions, wording, secrets, start and stop with stand-ins |
| Integration | `backend/tests/test_*_integration.py` | The real routes over HTTP on a real PostgreSQL, in a throwaway database |
| Whole case | `test_demo_integration.py` | The demonstration data from folder to report, compared with an answer key that the program did not write |
| Desktop | `desktop/tests` | Logic, screens and the Electron app with a stand-in for the backend |
| Performance | `backend/tests/perf_measure.py` | 100,000 calls and 10,000 payments |
| Hostile questions | `backend/scripts/attack_models.py` | 19 questions to a real model |
| Assistant | `backend/scripts/compare_models.py` | 41 questions in 4 language forms, 30 of them held out. The held-out part was used on 23 December; a next change needs new ones |

Rules:

- Synthetic data only. Numbers are +91 90000 00xxx, addresses come from ranges for documentation.
- Expected numbers are counted by hand or by the generator, never copied from the program's output.
- A test is changed only when the requirement changed, and the reason is noted.
- Database tests use their own PostgreSQL server in a temporary folder (`backend/scripts/test_cluster.py`, since 26 December). They refuse to run anywhere else. Before that they used throwaway databases inside the real server.
- NIRIKSHA must be closed, because both servers use port 55432.
- The held-out questions are not used for improvements.

Commands start in the project folder.

```powershell
cd backend; .venv\Scripts\python.exe -m scripts.run_tests
```
