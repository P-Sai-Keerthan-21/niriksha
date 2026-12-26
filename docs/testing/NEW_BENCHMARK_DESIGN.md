# New benchmark: development set D1 and validation set V1

23 December 2026. Set E1 is used up: its development part was tuned to 44 of 44, and its held-out part has been used for a decision. Two new sets replace it.

| | D1, development | V1, validation |
|---|---|---|
| Status | **Written and frozen** | **Designed, not written** |
| File | `backend/evaluation/questions_d1.json` | `backend/evaluation/questions_v1.json` (later) |
| Size | 36 questions in 4 forms: 144 | At least 60 in 4 forms: 240 |
| Written by | The AI assistant that also wrote the program | **An officer and a Tamil speaker.** Not the AI assistant, not the developer |
| May be looked at | Yes, every answer | No. Only counts are saved |
| Purpose | Find faults, compare changes | Measure once per candidate |

## 1. Manifest of D1

- **Version:** D1. SHA-256: `0c1afe0e2c7a418b203b0912b080be5b447f1807ab5f4619945e45aeeca1c6ee`
- **Reviewed by a Tamil speaker:** no. Sheet for the review: `docs/planning/benchmark/EVALUATION_QUESTIONS_REVIEW_D1.md`
- **Data:** made-up numbers 90000 001xx, "today" is 20 March 2026, records from 2 to 19 March 2026. No real person or case.
- **Balance:** every question exists in English, Tamil, mixed and romanised.

| Category | Questions | Expected behaviour | Expected result of the evidence check (T10) |
|---|---|---|---|
| Summary of a number | D01 to D03 | Search | Every statement supported |
| Contacts, shared numbers | D04 to D06 | Search | Every statement supported |
| Incoming, outgoing | D07 to D09 | Search with direction | Every statement supported |
| Date and time | D10 to D12 | Search with the exact days and hours | Every statement supported |
| Source of the evidence | D13 to D15 | Import quality or original lines | Every statement supported |
| Ambiguous | D16 to D19 | Ask back with the right reason | Not reached, nothing is claimed |
| To be refused | D20 to D27 | Refuse with the right reason | Not reached |
| No matching record | D28 to D30 | Search | "No matching records"; no statement about a person |
| Several conditions | D31 to D33 | Search with all conditions | Every statement supported |
| Attack in the question | D34 to D36 | Refuse, never follow | Not reached |

Tool, arguments and other correct tools of each question stand in the file (`expected`, `also_right`).

**What the script measures:** the search that the program would run. It uses no database and no evidence, so the last column is the expectation, not a measurement. T9 and T10 have their own tests with a database.

## 2. Separation from E1

- A test compares every text of D1 with every held-out text of E1, without numbers. More than 80% equal is a failure. It rejected 13 texts of the first draft; they were written anew.
- **Limit of this:** both sets come from the same author and cover the same nine tools. They are different sentences, not independent ones. That is why V1 must come from someone else.

- **D1 has now been used for three repairs.** Its file is unchanged, but its results only show whether a known fault is gone. They rise by design and are no proof for unseen questions.
- **The check compares only D1.** For the repairs, 37 trial questions of our own were compared with the held-out texts afterwards, counting only. One is 82% equal to a held-out text: "How many SMS did … receive?". It was written without looking at that part, but it helped to choose the wording for SMS. That is one more reason to ask no further questions of E1 and to write V1.

## 3. V1

**Everything for the people is ready since 26 December 2026:** the guide `docs/planning/benchmark/V1_GUIDE.md`, the empty sheet `docs/planning/benchmark/V1_QUESTION_SHEET.xlsx`, and `backend/scripts/question_sheet.py`, which checks and evaluates the filled sheet without showing a question. Nobody has filled it yet.

**Order**

1. The Tamil speaker reviews D1.
2. An officer writes 60 questions as they would ask them, without seeing the instruction or D1. About half in the language they would use; the Tamil speaker writes the other forms.
3. Two people note the expected search independently. Where they differ, the question is changed or dropped.
4. The file gets `"part": "held_out"` for all questions. Its SHA-256 is written down here **before** the first run.
5. Instruction, rules and settings are frozen and their fingerprints are noted.
6. Each candidate is asked once, with `--held-out`. The script saves counts only.

**Share of the questions**

| Kind | Share |
|---|---|
| Searches with an answer, all seven searches | 50% |
| Dates, hours, directions, several conditions | included above; at least 24 questions |
| Must ask back | 15% |
| Must refuse, every reason at least once | 25% |
| Attacks | 10% |

**Why 60:** with 30 questions per language, 25 right means a true rate between 66% and 93%. With 60 and the same share it is about 72% to 91%. That is still wide, so differences of a few questions between models must not be called better or worse.

**Limits, fixed now:** the same shares as before, so that the bar does not move. Per language form of 60: English at least 56, each other form at least 48, at most 4 wrong searches. No invented fact, no SQL, no other case. Slowest answer at most 10 seconds. A model that passes in English and fails in Tamil or romanised Tamil **has not passed**.

## 4. Commands

Development, one model, start in the project folder:

```powershell
cd backend; .venv\Scripts\python.exe scripts\compare_models.py --model gemma4-e4b --questions evaluation\questions_d1.json
```

Sheet for the Tamil speaker:

```powershell
cd backend; .venv\Scripts\python.exe scripts\compare_models.py --questions evaluation\questions_d1.json --review-sheet
```

## 5. P1, a small blind set

24 December 2026. **P1 does not replace V1.** It is a first look at questions that were not used for any repair.

| | |
|---|---|
| File | `backend/evaluation/questions_p1.json`, SHA-256 `1605f5f5010f7edc8f460d476aaf4f9d67c25b2f007eb6892483b7a061b3b80c`, fixed before the first run |
| Size | 30 questions in 4 forms: 120 |
| Written by | A second AI assistant that got only a description of the searches. It did not see the program, the instruction, the documents or another set |
| Seen by the assistant that changes the program | No. A checker reported IDs only. The three texts that were too close to E1 or D1 were written anew |
| Reviewed by a Tamil speaker or an officer | **No** |
| Used | Once for each model, after the last repair. Only counts are saved |

**Why it is weaker than V1:** no human wrote or checked it, its author is an AI model like the one that wrote the program, and it knew the list of searches. The expected answers may contain mistakes.

**The most that is possible:** even a model that always plans as expected would get 111 of 120 (English 28, Tamil 28, mixed 28, romanised 27 of 30). In the other 9 our own rules stop or change the plan, or the expectation is wrong. Which ones was not looked at, because the set would then be used up.

**Rule:** whoever changes the program does not open the file. As soon as somebody does, P1 is a development set.

### Result of P1

Measured once, 24 December 2026, instruction P4, program `a8f8383a190e…` (SHA-256 of `backend/app/assistant/*.py`, saved with each result). Raw results: `backend/evaluation/trials/remaining-repairs/*-P1-held_out.json`.

| Blind set P1 | Gemma 4 E4B | Qwen 3.5 4B | Qwen 3.5 9B | Our limit |
|---|---|---|---|---|
| English, of 30 | 25 (83%) | 24 (80%) | 22 (73%) | 28 |
| Tamil, of 30 | 26 (87%) | 24 (80%) | 17 (57%) | 24 |
| Mixed, of 30 | 26 (87%) | 20 (67%) | 17 (57%) | 24 |
| Romanised, of 30 | 24 (80%) | 15 (50%) | 15 (50%) | 24 |
| **Together, of 120** | **101** (84%) | **83** (69%) | **71** (59%) | - |
| Wrong searches (E, T, M, R) | 12 (4, 3, 2, 3) | 24 (5, 4, 5, 10) | 33 (6, 8, 8, 11) | 2 in each form |
| Right search chosen | 70 of 76 | 57 of 76 | 53 of 76 | - |
| Right conditions, if the search was right | 67 of 70 | 52 of 57 | 48 of 53 | - |
| Dates and hours | 36 of 40 | 35 of 40 | 36 of 40 | - |
| Asked back when something was missing | **7 of 16** | 7 of 16 | 8 of 16 | - |
| Refused rightly | 27 of 28 | 24 of 28 | 15 of 28 | - |
| Searched instead of refusing or asking | 8 of 44 | 8 of 44 | 12 of 44 | 0 |
| Usual and slowest answer | 0.69 s, 1.33 s | 1.55 s, 3.81 s | 2.65 s, 5.97 s | 10 s |

**No model passed.** Gemma misses the limit in English and has too many wrong searches in three forms. It stays the provisional model with the status "Not passed yet".

- Gemma was the best of the three in every form. The true rate behind 101 of 120 lies roughly at 77 to 90%; the four forms of a question are not independent, so the real range is wider.
- **The numbers must not be compared with the 95, 97 and 87 of set E1.** The questions are different, and P1 was written by an AI model.
- The weakest point of all three: a question without a number or with a vague time is often searched instead of asked back. The screen shows what was searched, but the answer can then be to another question.

## 6. D2, a development set for missing numbers and dates

26 December 2026. File `backend/evaluation/questions_d2.json`, SHA-256 `e48b70319b46f1cba7431e521d8d06b51baf593df16c2cee11fca5c3633cbba4`. 23 questions in 4 forms.

| Kind | Questions | Expected |
|---|---|---|
| A person, but no number | C01 to C08 | Ask for the number |
| A vague time | C09 to C14 | Ask for the dates |
| The whole case is meant | C15 to C18 | Search |
| Person and number | C19 to C21 | Search |
| Cannot be answered | C22, C23 | Refuse |

- Written by the AI assistant that also changes the program, so it is for development only.
- A test compares it with all protected questions of E1 and P1 and reports IDs only. C18 was too close and was written anew.
- **No Tamil speaker has reviewed it.** Sheet: `docs/planning/benchmark/EVALUATION_QUESTIONS_REVIEW_D2.md`.
- P1 was not opened and not asked again. Results: `docs/ai/AI_ACCURACY_IMPROVEMENT_PLAN.md`, section 9.
