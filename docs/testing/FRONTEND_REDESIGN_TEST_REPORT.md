# NIRIKSHA: test report of the interface phase

23 December 2026, on the development computer (Windows 11, RTX 5050 Laptop, 8 GB). Only invented data.

## 1. Results

| Check | Command, from the project folder | Result |
|---|---|---|
| Types | `cd desktop; npm run typecheck` | Passed |
| Code rules | `cd desktop; npm run lint` | Passed |
| Small window tests | `cd desktop; npm test` | 111 of 111 (before: 93) |
| Paths in the real window, invented backend | `cd desktop; npm run e2e` | 28 of 28 (before: 23) |
| All screens in 6 settings, 216 pictures | same command | 6 of 6 |
| All backend tests with PostgreSQL | `cd backend; .venv\Scripts\python.exe -m scripts.run_tests` | 574, 0 failed, 4 skipped (before: 569) |
| The 3 skipped tests with the real Ollama | `$env:TN_MODEL_TESTS='1'`, then `unittest tests.test_assistant_model.RealRuntimeTests` | 3 of 3, 50.9 s |
| The skipped test of the whole demonstration, real window, PostgreSQL and Gemma | `$env:TN_DESKTOP='1'; $env:TN_TEST_MODEL='1'; $env:TN_PG_INTEGRATION='1'`, then `unittest tests.test_desktop_integration` | Passed, 57.8 s |
| Connections during that demonstration | `backend/scripts/watch_connections.py 105` | 229 looks, only 127.0.0.1, nothing outside |
| Normal start with the existing database | `cd desktop; npm start` | Right title, same data folder, closed cleanly, no process left |

In the table, "4 skipped" are the four tests in the next two rows. So every existing test ran.

## 2. New tests

| Test | What it would catch |
|---|---|
| Search, sorting and selection of evidence | Confirming a file that is hidden by the filter |
| Import finished on another screen | No message, or no way back |
| Keys | A key that works behind a window |
| Movement | Anything longer than 0.2 s, or movement although Windows asks for less |
| Tab through the case page | A control without a visible focus |
| Names, IDs, headings on all screens | A control that a screen reader cannot name |
| Contrast of the navy frame | Unreadable menu or status bar |
| State of the services | An old "Connected" after the backend hangs |

## 3. Failures on the way

| Failure | Cause | Repair |
|---|---|---|
| Settings behind the lock said "Loading" for ever | Fault in the new code | Program repaired |
| The steps of reading a scan were sometimes missed | The invented backend was too fast for the test | Longer steps in the test |
| Movement test found 1 second | The turning circle repeats without an end | Test counts only movements that end |
| Focus test found a ring under 2 px | The browser rounds 2 px down with this screen scaling | Test allows the rounding |
| Focus test ended before the menu | Page has more than 40 controls | Test goes on until it has seen the menu |

No existing test was removed. One was made slower (scan), and the window tests now run side by side.

## 4. Before and after

`docs/ui/BEFORE_AFTER.png`: dashboard, case overview, evidence, question, leads, all 1280×720.

## 5. Not tested

- With the network switched off.
- By an officer, a Tamil speaker or with a screen reader.
- On a second computer, and as an installed package. **The installer was not built again.**
- With hundreds of real files. Pages and sorting were tested with invented lists.
