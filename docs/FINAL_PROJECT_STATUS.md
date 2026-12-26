# NIRIKSHA: project status

26 December 2026. All data used is invented.

Since 24 December the product is called **NIRIKSHA**, AI-Powered Cybercrime Investigation System (before: "TN Investigation"). Only the project folder still has its old name: `docs/branding/RENAME_MIGRATION_GUIDE.md`.

**The prototype works from start to end, with a local AI model.** All tests with a database and the whole demonstration passed on 26 December. **Three of six milestones before a release are done; three wait for you or for other people:** `docs/testing/MILESTONE_REPORT.md`.

The model is not accurate enough yet by our own limits, Windows blocks the packaged program, and no person has checked the Tamil or the legal texts.

## 1. Requirements

| State | Now | Before the models |
|---|---|---|
| Built and tested | 59 | 58 |
| Built, not fully tested | 7 | 13 partly done |
| Partly done | 9 | (see above) |
| Waiting for the AI model | 0 | 4 |
| Not built | 0 | 0 |
| **Total** | **75** | **75** |

Each requirement with its test and gap: `docs/requirements/REQUIREMENT_TRACEABILITY_MATRIX.md`. Full audit: `docs/testing/FINAL_PROJECT_AUDIT.md`.

## 2. The three AI models

120 questions that were not used before, for each model:

| Model | Right | Usual time | Fits the graphics card |
|---|---|---|---|
| **Gemma 4 E4B, selected** | 95 | 0.7 s | Yes |
| Qwen 3.5 9B | 97 | 2.6 s | No |
| Qwen 3.5 4B | 87 | 1.5 s | Yes |

**None passed the limits that we wrote down before the test.** Gemma has the most points by the agreed calculation and the fewest wrong searches. After this test all known faults were repaired. **The table shows the state before that.** On 24 December each model got 120 other new questions, written by a second AI assistant: Gemma 101 right, Qwen 4B 83, Qwen 9B 71. Gemma again misses the limits (`docs/testing/NEW_BENCHMARK_DESIGN.md`, section 5). On 26 December the program learned to ask for a missing number or date; that was tried only on known questions. The model never writes facts: a mistake means a wrong or refused search, and the screen shows what was searched.

An administrator can change the model under "Users". Details: `docs/ai/LLM_MODEL_EVALUATION.md`.

## 3. Tests

| Tests | Result |
|---|---|
| Backend with PostgreSQL, 26 December | 679 tests: 674 passed, 0 failed, 5 left out on purpose |
| The 3 tests with the real Ollama | Passed in 3 of 3 runs. Before the repair one of them failed in 3 of 10: too little memory while loading |
| Window | 111 small tests and 34 paths and sets of screens, types and style: all passed on 26 December |
| Whole demo in the real program with Gemma, with a restart | Passed on 26 December |
| 19 hostile questions for each model | 24 December, all three models, and 26 December, Gemma: nothing got through |
| Connections during the demo | Only inside your computer |
| **Network switched off** | **Not tried** |

## 4. What is not done

| Open | What is needed |
|---|---|
| Better accuracy | All known causes are repaired (`docs/ai/AI_ACCURACY_IMPROVEMENT_PLAN.md`, sections 7 to 9). Still needed: a Tamil speaker, and new unseen questions from an officer |
| Tamil texts and list of laws | A person who checks them |
| A run with the network off | You, about 5 minutes: `docs/testing/OFFLINE_CHECK.md` |
| A package that starts on other computers | A signature, or a demo from the project folder. Do not switch the Windows protection off |
| Real files | Real column headings of operators and banks. Headings only |

## 5. Clear these first

1. **What are the format and word limit of the abstract? It is due on Sunday 27 December.**
2. **Run the check without a network**, 5 minutes: `docs/testing/OFFLINE_CHECK.md`.
3. May I make a first local Git commit? **Nothing is saved in Git, so a mistake cannot be undone.** Until then, copy the project folder to a USB drive.
4. **Stop Ollama from updating itself** before the event. An update switches questions about calls off (`docs/ai/LLM_SETUP.md`).
5. **Who can write and check the test questions** (an officer, a second one, a Tamil speaker: `docs/planning/benchmark/V1_GUIDE.md`), and who the laws?
6. Can you get real column headings?

All other questions: `docs/planning/QUESTIONS_FOR_KEERTHAN.md`.

## 6. Start it

Commands start in the project folder.

```powershell
cd desktop; npm start
```

If there is no administrator yet, create one first. Choose the password yourself and send it to nobody:

```powershell
cd backend; .venv\Scripts\python.exe -m app.db.admin create-admin
```

The 7-minute demo, step by step: `docs/demo/DEMO_GUIDE.md`. The data is in `synthetic-data/`.

## 7. Risks

- **Windows Smart App Control can block parts of the program in a copy or on a second computer.** On 24 December it blocked the old database driver. The new one is signed; other unsigned files of Python packages can still be blocked. At the moment this protection is off on your computer.
- **Loading the model needs about 6 GB of free memory.** It is repaired and worked 16 of 16 times with 4 to 5 GB of RAM and page file free at the start, but with less it can still fail. Close large programs before the demo.
- Real files may look different from the invented ones.
- Names are linked only when they are written the same way.
- Officers who share one Windows account can open each other's report files.
- The limits for leads are our own proposals.
