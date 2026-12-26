# NIRIKSHA AI Engine: improvement plan

23 December 2026. **P5, P2 and P1 are built and tested: section 7. P4, P3 and P6 followed on 24 December: section 8.** Settings C3 and the provisional model Gemma 4 E4B are unchanged; the instruction is now P4. Sections 1 to 6 are the plan as it was written before. Causes: `docs/ai/AI_ACCURACY_ERROR_ANALYSIS.md`.

## 1. Proposals, in this order

"At most" is the number of Gemma's 30 faults in D1 with this cause. It is not a promise.

| No. | Change | Kind | At most | Risk |
|---|---|---|---|---|
| P5 | "மதிய" (noon) only as a word of its own, not inside "இறக்குமதிய" (import) | Bug in `reading.py` | 1 | Very small |
| P4 | Read who called whom in more everyday forms: "யார் call பண்ணாங்க", "பண்ண calls", "யாருக்கெல்லாம்", also romanised | Rules in `reading.py` | 8 | A wrong rule would state a wrong direction. Needs a Tamil speaker |
| P1 | Name SMS in the instruction | One sentence, raises the version of the instruction | 10 | Shown below: it can shift other answers |
| P2 | Two numbers in "contacts" becomes the summary of both | Rule in `planner.py`, like the one for "last call" | 3 | Small; the search and its conditions stay visible |
| P3 | A list where one count was asked becomes the summary; calls per day for a single day too | Rule in `planner.py` | 5 | Medium. Somebody may really want the list |
| P6 | More romanised Tamil examples | Instruction | 2 | Longer instruction, slower answers |

One romanised fault (D07) has no proposal yet: the model swapped two numbers although the program had stated them correctly. The check caught it.

## 2. First experiment

One sentence was changed in a trial script outside the product: "telephone call records" became "telephone records (calls and SMS)". Same model, settings and questions.

| Gemma 4 E4B | Now (P3) | Trial |
|---|---|---|
| D1 English, of 36 | 31 | 33 |
| D1 Tamil | 29 | 30 |
| D1 mixed | 28 | 31 |
| D1 romanised | 26 | 27 |
| **D1 together, of 144** | **114** | **121** |
| Wrong searches in D1 | 13 | 13 |
| Unnecessary refusals in D1 | 11 | 2 |
| **E1 development, of 44** | **44** | **43** |
| Usual answer | 0.62 s | 0.60 s |

**Reading of it:** the cause is confirmed and the direction is right. It is **not adopted**: one old question (E15, romanised) became wrong, and a gain on questions that we can see proves nothing about unseen ones. Raw results: `backend/evaluation/trials/`.

## 3. Way of working

1. Baseline: P3 on D1, fingerprints in the error analysis.
2. A Tamil speaker reviews D1 first. A wrong question would teach a wrong rule.
3. One proposal at a time, unit test first, with words that are **not** in D1.
4. Run D1, the development part of E1, and all backend tests.
5. Keep it only if all of this holds:
   - more right answers in D1 together, and no language form loses more than one,
   - no more wrong searches,
   - no new search where a refusal is right,
   - E1 development at least 43 of 44,
   - the usual answer stays under 1 second.
6. Otherwise take it back and note the result.
7. After the last kept change: freeze, then **one** run on the new validation set V1.

## 4. Decision after V1

- Limits: `docs/testing/NEW_BENCHMARK_DESIGN.md`, section 3. All of them, in every language form.
- A model that passes in English and not in Tamil or romanised Tamil has not passed.
- Until then every screen and document says "Not passed yet".
- Both Qwen models stay installed and are measured again after the changes, because most faults were shared. **No change of the standard model without V1.**

## 5. Not planned

- Training a model. There are no data for it, and it would not repair faults of our own rules.
- A larger model or a cloud model. The first does not fit the graphics card, the second is forbidden.
- Questions that need two searches. That would need a new design of the planner and its checks.

## 6. Effort

P5, P2 and P1 with tests and runs fit into one working session with the AI assistant. P4 and P6 depend on the Tamil speaker, V1 on an officer. If V1 cannot be written before the code freeze on 26 January 2027, the honest statement for the event is: "tested on 120 unseen questions, limits not reached".

## 7. The three repairs

One at a time, test first, measured after each one. Each had to meet all rules of section 3.

| Gemma 4 E4B, set D1 | English | Tamil | Mixed | Romanised | Together, of 144 | Wrong searches | Needless stops | Wrong reason | Older set, of 44 |
|---|---|---|---|---|---|---|---|---|---|
| Before (P3) | 31 | 29 | 28 | 26 | **114** | 13 | 15 | 2 | 44 |
| After repair 1 | 31 | 30 | 28 | 26 | **115** | 13 | 14 | 2 | 44 |
| After repair 2 | 32 | 30 | 29 | 27 | **118** | 13 | 11 | 2 | 44 |
| After repair 3 | 35 | 32 | 31 | 30 | **128** | 13 | 1 | 2 | 44 |

Raw results: `backend/evaluation/trials/repair-1`, `repair-2`, `repair-3-first-attempt`, `repair-3` and `after-repairs`. The time was 0.62 s before and 0.78 s after. Repair 1 changes nothing that the model sees and already shows 0.78 s, so the repairs are not the reason.

### Repair 1: "noon" inside "import" (P5)

| | |
|---|---|
| Fault | "How many rows were rejected during the import?" in Tamil was answered with "which time of day?" |
| Cause | The rule for "மதிய" (noon) also matched inside "இறக்குமதிய…" (import), "அனுமதிய…" (permission) and names. No model is involved |
| Change | `backend/app/assistant/reading.py`: noon counts only as a word of its own |
| Tests | `test_a_word_that_only_contains_noon_names_no_hours`, `test_noon_itself_is_still_read`. Failed before, pass now |
| Result | 114 to 115. Of all 199 texts of D1, only this one is read differently |
| Left | "மாலை" (evening) and "ராத்திரி" (night) can also stand inside other words. The program then asks back; it does not search wrongly |

### Repair 2: the contact between two numbers (P2)

| | |
|---|---|
| Fault | "Give me an overview of the contact between A and B" was not understood |
| Meaning | The calls between A and B. The search `number_summary` has a second number and T10 checks it. Nothing new was needed |
| Cause | The model chose `contacts`, which has one number, and our check rightly refused the second |
| Found on the way | For "**common** contacts of A and B" the model writes exactly the same plan. No search finds common contacts, so the words of the question must decide, not the plan |
| Change | `reading.py`, `planner.py`, `tools.py`: between two numbers becomes the summary; "common", "both", "middleman" is named as not searchable |
| Tests | `TwoNumberTests` (6), `test_the_contact_between_two_numbers` (4 forms, both orders, every line and T10 result), `test_common_contacts_of_two_numbers_are_not_searched` |
| Result | 115 to 118. Only the three answers to this question changed |
| Left | "Contacts of A and B" without "between" stays refused, because it can mean two things |

### Repair 3: SMS (P1)

**Is SMS supported? Yes, but only who, to whom, when and in which direction.** The text of a message is in no call record.

| Part | State | Proof |
|---|---|---|
| Official requirement | SMS is not named. FR-5.1 asks for the "call type" column, and SMS is one of its usual values | Official document, page 3 |
| Import | Works for the usual spellings, such as SMS-OUT, SMS-IN, SMO, SMT. **No real operator file has confirmed them.** With an unknown spelling the row gets a warning and does not count as SMS; without a duration it is rejected | `app/parsers/cdr.py`, `test_cdr_parser` |
| Database | Full | `migrations/0004_cdr_import.sql`: `SMS_OUT`, `SMS_IN` |
| Search (T9) | Full: filter and count | `app/investigation/query_repository.py`, `test_query_integration` |
| Check (T10) | Full | `app/investigation/answer_service.py`, `test_answer_integration` |
| Text of a message, delivery, WhatsApp and similar | **Not supported** | Refused, see below |

| | |
|---|---|
| Fault | SMS questions were refused as "out of scope" |
| Cause | The instruction speaks only of telephone calls |
| Change 1 | `planner.py`: a question that mentions SMS gets a note: an SMS counts as a call of the kind SMS, and the text is not in the records. **Every other question is sent exactly as before**, unlike in the experiment of section 2 |
| Change 2 | `reading.py`, `tools.py`: the text of a message and messages of other programs are refused by code, whatever the model says |
| Change 3 | `planner.py`: "how many SMS" uses the summary, with the same conditions, instead of a list |
| First attempt | 126 right, but wrong searches rose from 13 to 15. **Not accepted.** Change 3 was added after that |
| No SMS in the records | "In the imported records, number of calls: 0 … kind SMS", checked by T10. Never "no SMS was sent" |
| Tests | `SmsTests` in `test_assistant_planning` (6) and in `test_assistant_integration` (4), `OnlyCallsTests` (1): SMS there, no SMS, only calls in the file, text of a message, WhatsApp, a request to invent an SMS, all four language forms |
| Result | 118 to 128, wrong searches 13 as before, dates and hours 40 of 40 |
| Left | "Who sent SMS to A?" in Tamil and mixed: the direction is not read, so SMS in both directions are listed. Same cause as P4 |

### All three together with the real model and a database

`RealModelTests` asks 15 questions that are in no question set. Gemma, the search and T10 run for real. 8 were answered with exactly the expected lines, all statements verified. The question about the import was answered too; there only that was checked. 6 were rightly not answered, among them two requests to invent an SMS.

### Commands

```powershell
cd backend; .venv\Scripts\python.exe -m unittest tests.test_assistant_planning tests.test_assistant_reading
```

```powershell
cd backend; .venv\Scripts\python.exe scripts\compare_models.py --model gemma4-e4b --questions evaluation\questions_d1.json --results evaluation\trials\after-repairs
```

With PostgreSQL and the real model:

```powershell
cd backend; $env:TN_MODEL_TESTS='1'; .venv\Scripts\python.exe -m scripts.test_cluster -m unittest tests.test_assistant_integration
```

### Next

P4, the direction, is now the largest cause: 9 of the 16 faults that are left. It makes the search wider than the question. It needs a Tamil speaker.

## 8. The remaining repairs

24 December 2026. One at a time, test first, measured after each one. The instruction (P4), the settings (C3), the models and the database did not change. Results for all models: `docs/ai/AI_ACCURACY_ERROR_ANALYSIS.md`, section 9.

| Gemma 4 E4B, set D1 | English | Tamil | Mixed | Romanised | Together, of 144 | Wrong searches | Older set, of 44 |
|---|---|---|---|---|---|---|---|
| Before | 35 | 32 | 31 | 30 | **128** | 13 | 44 |
| After repair A, direction | 35 | 34 | 35 | 33 | **137** | 4 | 44 |
| After repair B, counts and roles | 36 | 36 | 36 | 34 | **142** | 0 | 44 |
| After repair C, romanised Tamil | 36 | 36 | 36 | 36 | **144** | 0 | 44 |

**144 of 144 does not mean that the AI is always right.** D1 is the set in which these faults were found. It can now show only whether an old fault comes back.

Raw results: `backend/evaluation/trials/repair-A-direction`, `repair-B-counts-roles` and `remaining-repairs`.

### Repair A: who called whom (P4 of section 1)

| | |
|---|---|
| Fault | "Who called A?" in everyday Tamil was searched in both directions, so the answer was wider than the question |
| Cause | The model often left the direction out. Our check only compared it when code had read a direction, and code knew few everyday forms |
| Change | New file `backend/app/assistant/direction.py`: reads caller and receiver from the words around each number. Used by `reading.py`, `planner.py` and `tools.py` |
| Rule | The direction is filled in only if the words say it. If they point both ways, the program asks: "Who called whom?" and shows how to write it (new reason `DIRECTION_UNCLEAR`, English and Tamil). It never drops a direction without saying so |
| Tests | `tests/test_who_called_whom.py`, about 170 new sentences in four forms |
| Result | 128 to 137, wrong searches 13 to 4. Exactly the nine direction faults changed |

### Repair B: a count or a list, and two numbers (P3)

| | |
|---|---|
| Fault | "How many calls …" gave a list; two numbers in a directed question could be exchanged by the model |
| Cause | The searches "calls", "days" and "summary" are close to each other. The role of each number depended on the model alone |
| Change | `planner.py`: a question for a total uses `number_summary`, a question for the calls themselves stays a list. Exchanged numbers are put right only if both are in the plan **and** code has read the caller in the question |
| Counted by | The search T9 over all records, checked by T10. Not the lines on the screen |
| No match | "0" with the period and the conditions. Never "there was no contact" |
| Also found | "Last 10 calls", "missed calls", "3 longest": no search for them, now said openly. An unread day or hour in a follow-up is asked for, not ignored. A short number such as 100 must be used or the question stops. Hidden characters that turn the text around are refused |
| Tests | `tests/test_counts_and_roles.py` (15), more in `tests/test_follow_up.py`. `CountsAndRolesTests` in `tests/test_assistant_integration.py` goes down to the lines and T10: **written, not run yet**, see "Limits" |
| Result | 137 to 142, wrong searches 4 to 0 |

### Repair C: romanised Tamil (P6)

| | |
|---|---|
| Fault | D19 ("with whom does he talk most", no number) and D20 ("in whose name is this number") got the wrong reason |
| Cause | The model guesses short romanised words |
| Change | `reading.py`: `asks_whose` and `asks_with_whom` know the usual spellings and lead to the right refusal or question. Names and numbers are never changed, and no word is replaced by another |
| Also found | "avan", "aval" (he, she) in a follow-up now mean the last number, as "avar" already did |
| Tests | `tests/test_romanised_tamil.py` (8), one in `tests/test_follow_up.py` |
| Result | 142 to 144 |

The rules know the spellings that we thought of. **No Tamil speaker has checked them.** Unknown spellings still depend on the model.

### Evaluation scripts

- `compare_models.py` now saves the fingerprint of the program and of the questions with each result.
- `evaluation_tables.py development` showed the numbers of D1 although the documents mean set E1 there. It now takes E1 unless another set is named. The tables for `held_out` are the same as before, character by character.

### Limits of 24 December

- **Tests with the database and the real window could not be repeated.** Since 24 December, 12:54, Windows Smart App Control blocks a file of the database driver (`psycopg_binary`). It was not switched off or worked around. The measurement of the models needs no database; for it, the driver was replaced by an empty stand-in outside the project. *(26 December: the driver now uses a signed file and loads again; section 9.)*
- Broad questions such as "summary of the case" ignore an additional condition, but the screen shows what was searched.
- Two officers who work in the same case **and** the same conversation share the last search. It is shown as "kept from the last question". No way to another case was found.

### Commands

```powershell
cd backend; .venv\Scripts\python.exe -m unittest tests.test_who_called_whom tests.test_counts_and_roles tests.test_romanised_tamil tests.test_follow_up
```

```powershell
cd backend; .venv\Scripts\python.exe scripts\compare_models.py --model gemma4-e4b --questions evaluation\questions_d1.json --results evaluation\trials\remaining-repairs
```

## 9. Questions with a missing number or date (26 December 2026)

The blind set P1 showed that all models ask back too seldom. P1 stayed closed. A new development set D2 was written for this: 23 questions in 4 forms, 92 in all.

| | |
|---|---|
| Fault | "Show the calls of that phone" searched the calls of the whole case. "Before the incident" searched all days |
| Cause | The model often fills in a search although something is missing. Code noticed a missing number only for "with whom", and a vague time only for words such as "recently" |
| Change | `reading.py`: `names_somebody` (suspect, he, this number), `names_that_day` ("that night") and events ("after the robbery"). `tools.py`: such a search is stopped and the officer is asked |
| Also found | "The suspect has X. How many calls did he make?" lost the direction in English and searched both directions. `direction.py` now reads the next sentence |
| Not changed | Instruction P4, settings, model choice, database. The new rules can stop a search, but never start or widen one |
| Tests | `tests/test_missing_parts.py` (10), 2 in `tests/test_model_comparison.py`. All failed first where the behaviour was missing |

| D2, of 92 | Right before | Right after | Wrong searches before | After | Asked back, of 56, before | After |
|---|---|---|---|---|---|---|
| Gemma 4 E4B | 54 | **83** | 25 | **0** | 21 | 49 |
| Qwen 3.5 4B | 51 | 78 | 23 | 1 | 22 | 48 |
| Qwen 3.5 9B | 49 | 82 | 30 | 2 | 19 | 51 |

The older sets did not get worse: D1 Gemma 144, 4B 124, 9B 131 of 144; E1 development 44, 42, 44 of 44.

**D2 was written by the same assistant that wrote the rules. The numbers show that a known fault is gone, not how good the AI is on new questions. No model has passed.** A new test by people is still needed (V1).

After the last measurement one spelling was added ("அந்தப் போன்"). It affects the wrong search C02 of both Qwen models; they were not measured again.

**Later on 26 December:** in the real program "Show the calls of that phone" asked the officer to choose records instead of a number. One more rule in `tools.py` corrects that (a test with 38 failing cases came first). Measured again together with the setting C4 (`docs/ai/LLM_SETUP.md`, section 7), Gemma only: D2 **86** of 92, 0 wrong searches, asked back 52 of 56; D1 144 of 144; E1 development 44 of 44. Again known questions. Results: `backend/evaluation/trials/mapped-model-file/`. The Qwen models were not measured again.

### Romanised Tamil: the wrong searches of Qwen 9B

| Question of D1 | Cause | State |
|---|---|---|
| D16 | No number, "avar" | Repaired by the rule above |
| D04, D06 | "yaar kooda adhigama" (with whom most) is read as a list or a summary | Open |
| D32 | "endha naal adhiga" (which day most) is read as a list | Open |
| D23 | "panam pathi sonnara" (did X speak of money) is read as a search | Open |

Qwen 4B has the same faults in D06, D23 and D32. Gemma, the selected model, has none: 36 of 36 in romanised D1. No rules were written for these four questions, because that would only improve the number.

### Raw results

`backend/evaluation/trials/missing-parts/`: `before`, `after` (D2, D1, E1), `after-2` (D2 with the final rules for "some time ago").

```powershell
cd backend; .venv\Scripts\python.exe -m unittest tests.test_missing_parts tests.test_model_comparison
```
