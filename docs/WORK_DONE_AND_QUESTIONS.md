# NIRIKSHA: what is done, and what to clear first

> **Older version, from the afternoon.** The current result is in `docs/FINAL_PROJECT_STATUS.md`. The numbers below are out of date.

23 December 2026. Short version in simple words. All data used so far is invented.

## 1. Clear these first

Answer in this order. You can reply with the number and a few words, for example "2 yes".

| No. | Question | Why it is urgent | My recommendation |
|---|---|---|---|
| 1 | What is the format and word limit of the abstract? | **It is due on Sunday 27 December** | Look at the registration page or ask the organisers today |
| 2 | May I download one AI model, Gemma 4 E4B (6.1 GB)? | No final model is chosen. The present one refused a simple Tamil question. 4 requirements wait for this | Yes |
| 3 | Who can check the Tamil texts? | A machine wrote all of them | A Tamil speaker who knows police words |
| 4 | Can you get real column headings of CDR, IPDR, CAF and bank files? Headings only, no case data | Real files may look different from my invented ones | Ask a police or bank contact |
| 5 | Is a demo on your own computer enough, or must there be an installer? | Windows blocks the packaged program, because it is not signed | Demo on your computer. Do not switch the Windows protection off |
| 6 | Who can check the list of laws? | It was written from general knowledge | Someone from the Legal Cell. Until then, show it only with its warning |
| 7 | When may I make a first Git commit? | You said "not yet". Without one, old versions cannot be restored | Soon. Until then, copy the project folder to a USB drive |

All other questions can wait: `docs/planning/QUESTIONS_FOR_KEERTHAN.md`.

## 2. What is done

| Part | What it does |
|---|---|
| Login and users | Officers and administrators, password rules, lock, logout |
| Cases | Each officer sees only own and assigned cases |
| Evidence | Reads a folder, calculates SHA-256, never changes a file |
| Import | Calls, internet sessions, subscriber forms and bank statements, from text, Excel and PDF |
| Search | Contacts, calls, days, shared numbers, payments. Every result leads to its original line |
| Chat | Questions about call records. The program calculates and checks the answer; the AI only chooses the search |
| Analysis | Timeline, number profile, links between cases, seven kinds of leads, next steps |
| Documents | Case report, letters to operators and banks, email draft, own templates |
| Laws | Shown only when the officer asks, with a warning |
| Administration | Audit log with a check for changes, anonymised export |
| Screens | About 20, in English and Tamil |
| Security | A second AI agent reviewed it: 7 findings, 5 fixed, 1 reduced, 1 open |
| Demo | Two connected invented cases and a 7-minute guide |

## 3. Numbers

| What | Result |
|---|---|
| Official requirements | 75: 53 tested, 14 partly done, 4 waiting for the AI model, 4 optional ones not built |
| Backend tests | 501: 498 passed, 2 skipped, 1 failed beside other tests but passes when its group runs alone |
| Desktop tests | 82 unit tests and 21 window tests, all passed |
| Whole demo with the real backend | Passed |
| Accuracy of the AI | **Not measured** |

## 4. What is not done

- Choosing and measuring the AI model
- A package that starts on every computer
- Chat about bank, internet and subscriber records. They have their own screens
- Reading scanned papers (optional)
- A test with real files, on a second computer, and with the network switched off
- A check of the Tamil and the laws by a person

## 5. Start the program

Commands start in the project folder.

```powershell
cd desktop; npm start
```

If there is no administrator yet, create one first. You choose the password; do not send it to anyone:

```powershell
cd backend; .venv\Scripts\python.exe -m app.db.admin create-admin
```

The administrator then creates an officer account. Cases are opened with the officer account.

## 6. More detail

| Topic | File |
|---|---|
| Full status | `docs/FINAL_PROJECT_STATUS.md` |
| Demo, step by step | `docs/demo/DEMO_GUIDE.md` |
| Each requirement | `docs/requirements/REQUIREMENT_TRACEABILITY_MATRIX.md` |
| Tests | `docs/testing/FINAL_TEST_REPORT.md` |
| Security | `docs/testing/SECURITY_TEST_REPORT.md` |
