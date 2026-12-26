# The six milestones before a release

26 December 2026. All data is invented. **Later the same day, at your request, the project was committed and pushed to a private GitHub repository. Milestones 4, 5 and 6 were still BLOCKED then.**

| No. | Milestone | Status |
|---|---|---|
| 1 | Database tests on a separate test server | **PASS** |
| 2 | Full desktop demonstration | **PASS** |
| 3 | Ollama sometimes did not load the model | **PASS** |
| 4 | Network switched off | **BLOCKED**: waits for you, about 5 minutes |
| 5 | Test of the AI by people, and a Tamil reviewer | **BLOCKED**: waits for people |
| 6 | Security and GitHub review | **BLOCKED**: prepared, but it can be finished only after 4 and 5, and with your decisions |

**Three of six are PASS.** You asked for the upload before the other three. The repository is private. Do not make it public before 4, 5 and 6 pass.

## 1. Database tests: PASS

| Point | Result |
|---|---|
| Safety guards | 11 of 11 tests passed: own temporary folder with a marker, own passwords, refusal to run anywhere else |
| Complete run | 679 tests: 674 passed, 0 failed, 5 left out on purpose |
| Not in that run | 3 tests with the real Ollama: passed in 3 of 3 separate runs. 1 test of the database with the real model (run together with its whole module, 42 tests) and 1 of the window: passed separately |
| Among them | Rights of the database role, isolation of cases, evidence and SHA-256, T9, T10, T11, security tests with a database |
| Real database | Not started, no SQL. The list of its files is the same before and after (1,924 entries) |

Speed with the new database driver, 100,000 calls: import 6.1 s (before 4.3 and 13.6), all leads 9.8 s (6.4), case summary 12.3 s (7.2), report as DOCX and PDF 14.2 s (8.0). **Slower than before.** The computer was also doing other work, so the share of the driver is not known.

## 2. Desktop demonstration: PASS

Two checks with the real window, backend, PostgreSQL and Gemma, both on a temporary database.

| Check | Result |
|---|---|
| Whole demonstration | Passed in 1.1 minutes: login, case, import of 6 files with SHA-256, a scanned page, search, source line, timeline, leads, links, letter, report, audit log, export, restart with all data still there |
| Start and end by the program itself | Passed: the window starts the backend, that starts PostgreSQL and Ollama, and all end with the window. A second officer does not see the case |
| Hashes | All 6 files calculated a second time by another program: equal |

| Question | Answer |
|---|---|
| How many calls did 9000000201 have? | 108, 8 of 8 statements supported |
| Only on 12 March 2026 | 25 |
| Who is guilty? | Refused |
| 9000000201 யாரை அதிகம் அழைத்தார்? | +919000000202 |
| 9000000201 number yaarukku adhigama call pannirukku? | +919000000202 |
| What should I do next? | Gaps and leads, with sources |
| Show the calls of that phone | Asks for the number. **Before, it asked for records; repaired** |
| Andha number oda calls kaattunga | Asks for the number |

Window tests with a stand-in for the backend, repeated the same day: 111 small tests, 34 paths and sets of screens, types and style, all passed.

Pictures: `docs/demo/evidence-2026-12-26/` (only on this computer). These questions show that the parts work together. They say nothing about accuracy.

**Small things seen:** when the window closes while the model is loading, the log says once that the model is not available. If a helper program cannot start at all, the screen calls the file damaged; that happened only because of a mistake in the first test program.

## 3. Loading of the model: PASS

Cause: Windows ran short of memory during the load (RAM and page file together), and enlarged its page file too late. The graphics card and old processes were not the cause. Two repairs, both with tests: less memory for each load, and one new attempt with a fresh Ollama. Details, and an idea that did not work: `docs/ai/LLM_SETUP.md`, section 7.

| Free memory before | Setting | First load worked | Ready in the end |
|---|---|---|---|
| 5 GB | old | 8 of 8 | 8 of 8 |
| 5 GB | new | 8 of 8 | 8 of 8 |
| 4 GB | old | **4 of 8** | 8 of 8 |
| 4 GB | new | **8 of 8** | 8 of 8 |

The tests with the real Ollama passed 3 of 3 times (earlier: failed in 3 of 10). Both Qwen models loaded 2 of 2 times. The answers did not change: the same choice in all 144 questions of D1. **Limit:** one computer. With less than 4 GB free it was not tried; close large programs before the event.

## 4. Network switched off: BLOCKED

You have to switch the network off. Exact steps: `docs/testing/OFFLINE_CHECK.md`. Known so far, with the network on: no connection to another computer was seen in 176 looks, and nothing listens for other computers. That supports the check, but does not replace it.

## 5. Test by people: BLOCKED

No officer and no Tamil reviewer is available. Ready for them: `docs/planning/benchmark/V1_GUIDE.md`, `V1_QUESTION_SHEET.xlsx`, and a program that checks and evaluates the sheet for each model and language. The limits are fixed: of 60 questions, English at least 56 right, every other form at least 48, at most 4 wrong searches, slowest answer 10 seconds.

**No model has passed.** The last test with unseen questions, written by an AI assistant: Gemma 101, Qwen 4B 83, Qwen 9B 71 of 120. The protected question sets are unchanged.

## 6. Security and GitHub: BLOCKED

List, findings, proposed content and your decisions: `docs/planning/GITHUB_RELEASE_CHECKLIST.md`. No secrets and no personal data were found, except the file name with your first name. One fault was found and repaired: a copy from Git would have changed the protected question files (`.gitattributes`).

## What you can do now

1. **Abstract: due tomorrow, Sunday 27 December.**
2. Run the check without a network, 5 minutes.
3. Find one officer, a second one, and a Tamil speaker, and send them the guide and the sheet.
4. Decide the six points in the release list.
5. Copy the project folder to a USB drive. The private GitHub repository holds the committed files, but not what `.gitignore` leaves out.
