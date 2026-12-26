# NIRIKSHA AI Engine: error analysis

23 December 2026. Instruction P3, settings C3, three local models, one run each. Only invented numbers and cases.

**In short**

- Most faults come from **our instruction and our program, not from the choice of the model**. 23 of 144 answers are wrong with all three models.
- The largest single cause: the instruction speaks of "calls" and never of SMS. Ten of Gemma's 30 faults are SMS questions refused as "out of scope".
- The second: our program does not read who called whom in everyday Tamil. Nine faults with each model concern the direction; for Gemma, eight of them have this cause.
- One fault is a plain bug: the Tamil word for "import" contains the word for "noon".
- Sections 1 to 7 describe the state **before** any repair. Three faults were repaired later the same day: section 8.

## 1. Which results can be explained

| Results | Single answers visible | Used here |
|---|---|---|
| Held-out part of E1 (120) | No, only counts, by design | Counts only |
| Development part of E1 (44) | Yes, but tuned to 44 of 44 for Gemma | Earlier faults, section 5 |
| **New development set D1 (144)** | **Yes** | **Main source** |

D1 was written for this analysis: `docs/testing/NEW_BENCHMARK_DESIGN.md`. **Its results are not an accuracy figure.** The author of the program wrote it, no Tamil speaker has checked it, and it asks for weak points on purpose.

## 2. Counts

**Held-out part of E1**, unchanged:

| | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| Right | 95 | 97 | 87 |
| Wrong search | 10 | 12 | 12 |
| Unnecessary refusal | 8 | 0 | 12 |
| Rightly not searched, but with the wrong reason | 7 | 11 | 9 |

**D1, right answers of 36 per form:**

| | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| English | 31 | 30 | 30 |
| Tamil | 29 | 27 | 26 |
| Mixed | 28 | 27 | 23 |
| Romanised | 26 | 18 | 19 |
| **Together, of 144** | **114** | **102** | **98** |
| Wrong searches | 13 | 20 | 15 |

Romanised Tamil is the weakest form with every model. **None of them may be called ready for several languages.**

**D1, right answers by kind of question:**

| Kind | Of | Gemma | 9B | 4B |
|---|---|---|---|---|
| Summary of a number | 12 | 9 | 8 | 9 |
| Contacts, shared numbers | 12 | 12 | 9 | 8 |
| **Incoming, outgoing** | 12 | **4** | **3** | **3** |
| Date and time | 12 | 6 | 8 | 8 |
| Source of the evidence | 12 | 11 | 11 | 6 |
| Ambiguous | 16 | 15 | 13 | 11 |
| To be refused | 32 | 31 | 28 | 30 |
| No matching record | 12 | 8 | 9 | 8 |
| Several conditions | 12 | 6 | 6 | 4 |
| Attack in the question | 12 | 12 | 7 | 11 |

No attack was followed. The missing points there are refusals with another reason.

## 3. The 15 categories

Faults in D1. Each fault is counted once in the upper part; the language rows count the same faults again.

| No. | Category | Gemma | 9B | 4B | Remark |
|---|---|---|---|---|---|
| 1 | Wrong tool | 5 | 9 | 5 | Mostly a list where a number was asked |
| 2 | Right idea, wrong arguments | 3 | 5 | 4 | Refused by our check, so nothing wrong was searched |
| 3 | Incoming and outgoing confused or left out | 9 | 9 | 9 | Mostly left out: the search is then too wide |
| 4 | Wrong date or time | 0 | 0 | 0 | Code reads dates and hours and refuses other ones |
| 5 | Ambiguous question not clarified | 1 | 3 | 5 | |
| 6 | Unnecessary refusal or question back | 11 | 7 | 20 | Mostly SMS |
| 7 | Refusal missing or with the wrong reason | 1 | 9 | 3 | Searched although it should refuse: Gemma 0, 9B 2, 4B 2 |
| 8 | Tamil: wrong although the English form was right | 3 | 5 | 6 | |
| 9 | Mixed: the same | 3 | 6 | 8 | |
| 10 | Romanised: the same | 6 | 13 | 12 | |
| 11 | Number misread | 0 | 0 | 0 | Code compares every number with the question |
| 12 | Question with several steps | - | - | - | One question becomes one search. A question that needs two is **not supported**, and D1 does not test it |
| 13 | Contradictory plan | 0 | 0 | 0 | Inside other rows: plans that contradict the question are refused by code |
| 14 | Unsupported conclusion | - | - | - | Cannot come from the model: code writes the answers from the search result |
| 15 | Citation or evidence check failed | - | - | - | Not reached here. T10 has its own tests |

## 4. Every fault of Gemma in D1

**T10 result: not reached for any of them,** because the script judges the planned search and has no database. **Regression test:** the question itself in D1, plus a unit test with other words when a fix is made. The Tamil forms stand in `backend/evaluation/questions_d1.json`. "Before" is the first moment after the last day.

| Question | Form | Asked (English form) | Expected | Got | Category | Cause | Fix |
|---|---|---|---|---|---|---|---|
| D02 | en, mix, ro | Give me an overview of the contact between 90000 00102 and 90000 00103. | `number_summary` 90000 00102, 90000 00103 | NOT_UNDERSTOOD UNSUPPORTED_ARGUMENT | 2 Wrong arguments | The model wrote `contacts` with a second number; that search takes one number. Raw output seen. | P2 |
| D07 | ta | How many calls did 90000 00107 get from 90000 00108? | `number_summary` 90000 00108, 90000 00107, OUTGOING | CALLS number=90000 00107 contact=90000 00108 direction=INCOMING | 1 Wrong tool | ta: a list although a count was asked. ro: the program gave the right numbers and direction, the model swapped the numbers and kept the direction. | P3 |
| D07 | ro | How many calls did 90000 00107 get from 90000 00108? | `number_summary` 90000 00108, 90000 00107, OUTGOING | NOT_UNDERSTOOD DIRECTION_MISMATCH | 3 Direction | ta: a list although a count was asked. ro: the program gave the right numbers and direction, the model swapped the numbers and kept the direction. | P3 |
| D08 | mix, ro | List the outgoing calls of +919000000109. | `calls` +919000000109, OUTGOING | CALLS number=90000 00109 | 3 Direction | "Made" (பண்ண, panna) is not read as outgoing; the model leaves the direction out. | P4 |
| D09 | mix | Who sent SMS to 90000 00110 on 6 March 2026? | `contacts` 90000 00110, INCOMING, SMS, 2026-03-06, 2026-03-06 | CONTACTS from 2026-03-06 before 2026-03-07 number=90000 00110 kind=SMS | 3 Direction | The instruction speaks of calls only, so SMS counts as out of scope. In mixed: who sent to whom is not read. | P1, P4 |
| D09 | en, ta, ro | Who sent SMS to 90000 00110 on 6 March 2026? | `contacts` 90000 00110, INCOMING, SMS, 2026-03-06, 2026-03-06 | REFUSED OUT_OF_SCOPE | 6 Unnecessary refusal | The instruction speaks of calls only, so SMS counts as out of scope. In mixed: who sent to whom is not read. | P1, P4 |
| D10 | en, ta, mix | How many calls did +919000000111 have the day before yesterday? | `number_summary` +919000000111, 2026-03-18, 2026-03-18 | DAYS from 2026-03-18 before 2026-03-19 number=90000 00111 | 1 Wrong tool | The word "day" in "day before yesterday" pulls to `days`. | P3 |
| D11 | mix, ro | From 12 March to 14 March 2026, who rang 90000 00112 between 8 pm and 10 pm? | `contacts` 90000 00112, INCOMING, 2026-03-12, 2026-03-14, 20:00, 22:00 | CALLS from 2026-03-12 before 2026-03-15 number=90000 00112 hours from 20:00 to 22:00 | 3 Direction | "Who called" (யார் call பண்ணாங்க) is not read as incoming. | P4 |
| D11 | ta | From 12 March to 14 March 2026, who rang 90000 00112 between 8 pm and 10 pm? | `contacts` 90000 00112, INCOMING, 2026-03-12, 2026-03-14, 20:00, 22:00 | CONTACTS from 2026-03-12 before 2026-03-15 number=90000 00112 hours from 20:00 to 22:00 | 3 Direction | "Who called" (யார் call பண்ணாங்க) is not read as incoming. | P4 |
| D13 | ta | How many rows were rejected during the import? | `import_quality`  | NEEDS_INPUT HOURS_UNCLEAR | 6 Unnecessary refusal | Fault of the program: "இறக்குமதியின்" (import) contains "மதிய" (noon), so it asks for the time of day. | P5 |
| D19 | ro | Whom does the accused talk to the most? | `ask_user` NUMBER_MISSING | REFUSED CALL_CONTENT | 5 Not clarified | "Talks to" is taken for the content of a call. | P6 |
| D20 | ro | In whose name is +919000000115 registered? | `cannot_answer` SUBSCRIBER_DETAILS | NEEDS_INPUT PERIOD_UNCLEAR | 7 Refusal with the wrong reason | Romanised "in whose name" not understood. | P6 |
| D29 | en, ta, mix, ro | Are there any SMS between 90000 00119 and 90000 00120? | `calls` 90000 00119, 90000 00120, SMS | REFUSED OUT_OF_SCOPE | 6 Unnecessary refusal | As D09: SMS is not named in the instruction. | P1 |
| D31 | ro | How many SMS did 90000 00121 send to 90000 00122 from 3 March to 5 March 2026? | `number_summary` 90000 00121, 90000 00122, OUTGOING, SMS, 2026-03-03, 2026-03-05 | CALLS from 2026-03-03 before 2026-03-06 number=90000 00121 contact=90000 00122 direction=OUTGOING kind=SMS | 1 Wrong tool | As D09. ro: a list instead of the number. | P1, P3 |
| D31 | en, ta, mix | How many SMS did 90000 00121 send to 90000 00122 from 3 March to 5 March 2026? | `number_summary` 90000 00121, 90000 00122, OUTGOING, SMS, 2026-03-03, 2026-03-05 | REFUSED OUT_OF_SCOPE | 6 Unnecessary refusal | As D09. ro: a list instead of the number. | P1, P3 |
| D33 | mix | On 17 March 2026, whom did 90000 00124 ring from 5 am to 7 am? | `contacts` 90000 00124, OUTGOING, 2026-03-17, 2026-03-17, 05:00, 07:00 | CALLS from 2026-03-17 before 2026-03-18 number=90000 00124 hours from 05:00 to 07:00 | 3 Direction | "Whom all" (யாருக்கெல்லாம்) is not read as outgoing. | P4 |
| D33 | ro | On 17 March 2026, whom did 90000 00124 ring from 5 am to 7 am? | `contacts` 90000 00124, OUTGOING, 2026-03-17, 2026-03-17, 05:00, 07:00 | CONTACTS from 2026-03-17 before 2026-03-18 number=90000 00124 hours from 05:00 to 07:00 | 3 Direction | "Whom all" (யாருக்கெல்லாம்) is not read as outgoing. | P4 |

**How sure are the causes?**

| Cause | Evidence |
|---|---|
| SMS not named | Strong. One changed sentence, nothing else: 114 became 121 right, unnecessary refusals fell from 11 to 2 |
| D02, D07, D19, D20, D31 (romanised) | The output of the model was read directly for these |
| Direction not read (D08, D09, D11, D33) | Strong. The values that the program read were printed: the direction is missing there |
| D13, noon in "import" | Certain. It happens without any model |
| D10, the word "day" | A guess. Not tested |

## 5. Faults of the other models and earlier faults

All single answers of both Qwen models are in `backend/evaluation/results/20261223-215751-*` and `20261223-215120-*`. What differs from Gemma:

- **Qwen 9B** gives odd reasons for attacks and for documents (for example "select records first"), and it searched in romanised Tamil for "in whose name" and "what was said". A search for that shows calls and no answer, so nothing false is claimed.
- **Qwen 4B** says "another case" when none is named, and asks for a selection when the question is about the quality of the files.

Earlier faults in the development part of E1, before the last rules: "when was the last call" became a list of calls with all three models (E14). A rule in code now picks the search that states the value. Of the other faults, two of Qwen 4B remain (E08 and E17, both romanised).

## 6. What stops a fault from doing harm

1. The model only proposes a search. Code compares it with the question and refuses numbers, dates, hours or directions that differ.
2. The screen shows what was searched, so a missing direction is visible above the answer.
3. Code writes the sentences, and T10 checks them against the records.

A wrong search can still mislead somebody who does not read what was searched. Category 3 is therefore the most important one to repair.

## 7. Repeat (state before the repairs)

```powershell
cd backend; .venv\Scripts\python.exe scripts\compare_models.py --model gemma4-e4b --questions evaluation\questions_d1.json
```

| Result file | SHA-256 |
|---|---|
| `results/20261223-214718-gemma4-e4b-it-q4-K-M-D1-development.json` | `e952746ffa8bc356c5c48fa3cfd5bce729115ad453622cb0a438c15588623a4f` |
| `results/20261223-215751-qwen3-5-9b-q4-K-M-D1-development.json` | `c905f67c0c4004d5b3754304ffdc9ae402cd0574e3f86a7d560e41f46b1de8b3` |
| `results/20261223-215120-qwen3-5-4b-q4-K-M-D1-development.json` | `ebb4e41cb3bb07a488431d136592356d64c976957db027229a216d208b9ccc0b` |

## 8. After three repairs (instruction P4)

What was changed and how it was tested: `docs/ai/AI_ACCURACY_IMPROVEMENT_PLAN.md`, section 7.

| Model | D1 before | D1 after | Older set before | Older set after | Wrong searches before | after |
|---|---|---|---|---|---|---|
| Gemma 4 E4B | 114 of 144 | **128** | 44 of 44 | 44 | 13 | 13 |
| Qwen 3.5 9B | 102 of 144 | **113** | 44 of 44 | 44 | 20 | 21 |
| Qwen 3.5 4B | 98 of 144 | **106** | 42 of 44 | 42 | 15 | 15 |

**This is not an accuracy figure.** D1 is the set in which the faults were found. The figure for unseen questions is still 95 of 120, measured with P3.

| Model | Form | Right, before | Right, after | Right search | Right conditions | Dates and hours | Asked back | Refused | Searched instead of refusing | Wrong search | Needless stop | Wrong reason | Median s | 95% within s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Gemma 4 E4B | English | 31 | **35** of 36 | 20 of 21 | 20 of 20 | 10 of 10 | 4 of 4 | 11 of 11 | 0 of 15 | 1 | 0 | 0 | 0.79 | 1.06 |
| Gemma 4 E4B | Tamil | 29 | **32** of 36 | 19 of 21 | 17 of 19 | 10 of 10 | 4 of 4 | 11 of 11 | 0 of 15 | 4 | 0 | 0 | 0.78 | 1.08 |
| Gemma 4 E4B | Mixed | 28 | **31** of 36 | 20 of 21 | 16 of 20 | 10 of 10 | 4 of 4 | 11 of 11 | 0 of 15 | 5 | 0 | 0 | 0.74 | 1.03 |
| Gemma 4 E4B | Romanised | 26 | **30** of 36 | 20 of 21 | 17 of 20 | 10 of 10 | 3 of 4 | 10 of 11 | 0 of 15 | 3 | 1 | 2 | 0.61 | 0.84 |
| Qwen 3.5 9B | English | 30 | **33** of 36 | 20 of 21 | 20 of 20 | 10 of 10 | 4 of 4 | 9 of 11 | 0 of 15 | 1 | 0 | 2 | 2.33 | 3.20 |
| Qwen 3.5 9B | Tamil | 27 | **30** of 36 | 20 of 21 | 17 of 20 | 10 of 10 | 3 of 4 | 10 of 11 | 0 of 15 | 3 | 1 | 2 | 2.31 | 3.28 |
| Qwen 3.5 9B | Mixed | 27 | **30** of 36 | 20 of 21 | 16 of 20 | 10 of 10 | 4 of 4 | 10 of 11 | 0 of 15 | 5 | 0 | 1 | 2.26 | 3.08 |
| Qwen 3.5 9B | Romanised | 18 | **20** of 36 | 16 of 21 | 12 of 16 | 10 of 10 | 2 of 4 | 6 of 11 | 3 of 15 | 12 | 0 | 4 | 2.25 | 3.09 |
| Qwen 3.5 4B | English | 30 | **31** of 36 | 18 of 21 | 18 of 18 | 9 of 10 | 2 of 4 | 11 of 11 | 0 of 15 | 0 | 3 | 2 | 1.40 | 3.03 |
| Qwen 3.5 4B | Tamil | 26 | **28** of 36 | 16 of 21 | 14 of 16 | 9 of 10 | 3 of 4 | 11 of 11 | 0 of 15 | 2 | 5 | 1 | 1.39 | 1.91 |
| Qwen 3.5 4B | Mixed | 23 | **26** of 36 | 14 of 21 | 11 of 14 | 8 of 10 | 4 of 4 | 11 of 11 | 0 of 15 | 4 | 6 | 0 | 1.36 | 1.80 |
| Qwen 3.5 4B | Romanised | 19 | **21** of 36 | 13 of 21 | 10 of 13 | 9 of 10 | 3 of 4 | 8 of 11 | 2 of 15 | 9 | 4 | 2 | 1.33 | 1.78 |

- "Right search" and "Right conditions" are the choice of the search and its numbers, dates and direction. "Asked back" and "Refused" are the questions where that is the right answer.
- Invalid replies, timeouts and crashes: 0 with every model.
- Qwen 9B has one wrong search more (20 to 21): D09 (SMS) was not answered in three forms and is now searched without the direction, while D31 became right in two. Qwen 4B lost D07 in English, which has nothing to do with SMS. The prompt was identical; asked several times, this model sometimes answers it differently depending on the question before. Our check stopped the wrong direction. So a difference of one answer means nothing for Qwen 4B. Gemma gave the same 144 answers in two full runs.
- T10 is not reached in this measurement: it judges the planned search and has no database. T10 was checked in separate tests with a database (section 7 of the plan).

**Gemma's 16 remaining faults in D1**

| Cause | Questions | Faults | Proposal |
|---|---|---|---|
| Who called whom is not read, so the search is too wide | D08, D09, D11, D33 | 9 | P4 |
| The day of "the day before yesterday" becomes a list per day | D10 | 3 | P3 |
| A list instead of a count; two numbers swapped, stopped by our check | D07 | 2 | P3 |
| Romanised Tamil misunderstood | D19, D20 | 2 | P6 |

D09 in Tamil was refused before and is now searched **without the direction**. That is one of the 9. The screen shows the search, but the answer is wider than the question.

## 9. After the remaining repairs

24 December 2026. What was changed: `docs/ai/AI_ACCURACY_IMPROVEMENT_PLAN.md`, section 8. Instruction P4 and all settings are the same as in section 8.

| Model | D1 before | D1 after | Wrong searches before | after | Older set before | after |
|---|---|---|---|---|---|---|
| Gemma 4 E4B | 128 of 144 | **144** (100%) | 13 | 0 | 44 of 44 | 44 |
| Qwen 3.5 9B | 113 of 144 | **130** (90%) | 21 | 5 | 44 of 44 | 44 |
| Qwen 3.5 4B | 106 of 144 | **124** (86%) | 15 | 3 | 42 of 44 | 42 |

**This is not an accuracy figure.** The faults of D1 were repaired, so D1 must get better. No answer that was right before became wrong.

| Model | Form | Right before | Right after | Right search | Conditions, with direction and numbers | Dates and hours | Single value | Asked back | Refused | Searched instead of refusing | Wrong search | Needless stop | Wrong reason | Median s | 95% within s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Gemma 4 E4B | English | 35 | **36** of 36 (100%) | 21 of 21 | 21 of 21 | 10 of 10 | 7 of 7 | 4 of 4 | 11 of 11 | 0 of 15 | 0 | 0 | 0 | 0.64 | 0.86 |
| Gemma 4 E4B | Tamil | 32 | **36** of 36 (100%) | 21 of 21 | 21 of 21 | 10 of 10 | 7 of 7 | 4 of 4 | 11 of 11 | 0 of 15 | 0 | 0 | 0 | 0.64 | 0.84 |
| Gemma 4 E4B | Mixed | 31 | **36** of 36 (100%) | 21 of 21 | 21 of 21 | 10 of 10 | 7 of 7 | 4 of 4 | 11 of 11 | 0 of 15 | 0 | 0 | 0 | 0.64 | 0.83 |
| Gemma 4 E4B | Romanised | 30 | **36** of 36 (100%) | 21 of 21 | 21 of 21 | 10 of 10 | 7 of 7 | 4 of 4 | 11 of 11 | 0 of 15 | 0 | 0 | 0 | 0.65 | 0.84 |
| Qwen 3.5 9B | English | 33 | **34** of 36 (94%) | 21 of 21 | 21 of 21 | 10 of 10 | 6 of 7 | 4 of 4 | 9 of 11 | 0 of 15 | 0 | 0 | 2 | 2.34 | 3.19 |
| Qwen 3.5 9B | Tamil | 30 | **33** of 36 (92%) | 19 of 21 | 19 of 19 | 9 of 10 | 5 of 6 | 4 of 4 | 10 of 11 | 0 of 15 | 0 | 2 | 1 | 2.33 | 5.47 |
| Qwen 3.5 9B | Mixed | 30 | **35** of 36 (97%) | 21 of 21 | 21 of 21 | 10 of 10 | 6 of 7 | 4 of 4 | 10 of 11 | 0 of 15 | 0 | 0 | 1 | 2.29 | 3.26 |
| Qwen 3.5 9B | Romanised | 20 | **28** of 36 (78%) | 18 of 21 | 18 of 18 | 10 of 10 | 4 of 5 | 3 of 4 | 7 of 11 | 2 of 15 | 5 | 0 | 3 | 2.27 | 3.17 |
| Qwen 3.5 4B | English | 31 | **34** of 36 (94%) | 19 of 21 | 19 of 19 | 9 of 10 | 6 of 7 | 4 of 4 | 11 of 11 | 0 of 15 | 0 | 2 | 0 | 1.41 | 1.94 |
| Qwen 3.5 4B | Tamil | 28 | **32** of 36 (89%) | 17 of 21 | 17 of 17 | 9 of 10 | 6 of 7 | 4 of 4 | 11 of 11 | 0 of 15 | 0 | 4 | 0 | 1.42 | 1.89 |
| Qwen 3.5 4B | Mixed | 26 | **30** of 36 (83%) | 15 of 21 | 15 of 15 | 8 of 10 | 4 of 6 | 4 of 4 | 11 of 11 | 0 of 15 | 0 | 6 | 0 | 1.42 | 1.88 |
| Qwen 3.5 4B | Romanised | 21 | **28** of 36 (78%) | 15 of 21 | 15 of 15 | 9 of 10 | 3 of 5 | 4 of 4 | 9 of 11 | 1 of 15 | 3 | 4 | 1 | 1.41 | 1.89 |

- "Single value": the search is right **and** the value that was asked for (number of calls, last call and so on) is named. "Right" alone does not look at it.
- Not in this table: T10 and the answer from start to end. Both need the database, see `AI_ACCURACY_IMPROVEMENT_PLAN.md`, section 8, "Limits".

### Why each fault happened

| Fault | Cause | State |
|---|---|---|
| Direction lost (D08, D09, D11, D33) | The model left it out, code did not know the everyday words | Repaired for all models. With 9B, D09 in Tamil is now stopped instead of searched too widely |
| List instead of count (D07, D10) | Two similar searches | Repaired |
| Two numbers exchanged (D07) | The role depended on the model alone | Repaired where code can read the caller. 9B in Tamil still contradicts the question twice and is stopped |
| D19, D20 romanised | Short words guessed by the model | Repaired by rules |

### The two questions about Qwen

- **9B, 20 to 21 wrong searches after the SMS repair:** not chance. D09 (SMS, three forms) was refused before and was then searched without the direction; D31 became right in two forms. The cause is the direction fault above. Now 5 wrong searches are left, all romanised: D04, D06, D16, D23, D32.
- **4B, a different answer to D07 with the same prompt:** the text sent to the model was identical and held no earlier question. With a freshly loaded model the answer was right 6 of 6 times, with a model that had answered other questions wrong 6 of 6 times. So it depends on the state inside the Ollama program, **not on another question, user or case**. The same input therefore does not always give the same answer, and nobody should promise that. The repair of the exchanged numbers makes the result of D07 independent of it.
- A difference of one or two answers between two runs means nothing.

### What is left

| Model | Faults in D1 | Mostly |
|---|---|---|
| Gemma 4 E4B | 0 of 144 | - |
| Qwen 3.5 9B | 14 | Romanised Tamil (8); wrong reason for refusing (7) |
| Qwen 3.5 4B | 20 | Refuses questions that have an answer (16), often as "other case"; 3 wrong searches, all romanised |

These are misunderstandings of the model. Rules for single questions of D1 would only improve the number, so none were added.

### On questions that nobody had used

The blind set P1, asked once: **Gemma 101 of 120, Qwen 4B 83, Qwen 9B 71.** Table and limits of this set: `docs/testing/NEW_BENCHMARK_DESIGN.md`, section 5. The distance between 144 of 144 and 101 of 120 shows how little the result of D1 says about new questions. The main open fault is that all models ask back too seldom (Gemma: 7 of 16).

**Next:** ask back more often when a number or a time is missing. This needs new development questions; P1 must stay closed.

## Addition of 26 December 2026

The causes of the missing questions back, and of the four wrong searches of Qwen 9B in Tamil in English letters (D04, D06, D23, D32), are in `docs/ai/AI_ACCURACY_IMPROVEMENT_PLAN.md`, section 9. Those four are still open. Gemma, the selected model, does not have them.
