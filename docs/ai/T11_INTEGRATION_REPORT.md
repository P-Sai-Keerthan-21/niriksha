# NIRIKSHA AI Engine (T11): how the local model is connected

23 December 2026. Setup: `LLM_SETUP.md`. Measurements: `LLM_MODEL_EVALUATION.md`. Design: `docs/planning/T11_LOCAL_AI_DESIGN.md`.

**State: works from question to checked answer in the real window, with Gemma 4 E4B. The model's accuracy is below our own limits.**

## 1. The way of a question

| Step | Done by | Where in `backend/app/assistant/` |
|---|---|---|
| 1. Check login, case and request | Code | `service.py` |
| 2. Records other than calls, documents, next steps | Code, no model | `records.py`, `views.py` |
| 3. Read numbers, dates, hours, direction | Code | `reading.py` |
| 4. Choose one of seven searches | **Model**, as a form | `planner.py` |
| 5. Compare every field with the question | Code | `tools.py` |
| 6. Search | T9, code and fixed SQL | `app/investigation/query_service.py` |
| 7. Check sources and numbers | T10, code | `answer_service.py` |
| 8. Write the answer, English or Tamil | Code | `facts.py`, `answer_text.py` |
| 9. Record in the audit log | Code | `audit.py` |

The model takes part in step 4 only. It writes no answer, calculates nothing and cannot change the result of T10.

## 2. Allowed searches

Names checked in code. A name outside this list is refused.

| Search | Answers | Needs |
|---|---|---|
| `number-summary` | Counts, first and last call, total duration | A number |
| `contacts` | Who was in contact most | A number |
| `calls` | List of calls | - |
| `shared-numbers` | Numbers that occur in several files | - |
| `days` | Calls per day, busiest day | - |
| `import-quality` | How complete the imported files are | - |
| `record-sources` | Original lines | Selected records |

All use fixed SQL with parameters, a check of case access, limits for page size and time, and an audit entry. Tests: `test_query_integration` (19), `test_assistant_integration` (31).

## 3. Dates and times

| Words | Read as |
|---|---|
| 1 pm to 3 pm | 13:00 to 15:00, the end not included |
| Yesterday | The calendar day before, Indian time |
| Last 7 days | Today and the six days before |
| Last week | Monday to Sunday of the week before |
| "Night" without hours | The program asks back |
| "Calls from [date]" | The program asks: on that day, or since then? |
| "Receive" | Incoming calls |

Code reads these in English and Tamil and rejects a form with another date. The night in the **leads** (23:00 to 05:00, at least 3 calls) is a rule of its own; an officer can change it.

## 4. Changes in this task

| Change | Reason |
|---|---|
| Three models in `models.json`, one of them selected | Compare and switch without a change of code |
| Selection by the administrator, stored and recorded | Choice survives a restart |
| "Stop" ends a running question at once | A slow answer no longer blocks |
| Loading: 120 s, not counted as time of the question | The first question failed on a busy computer |
| One made-up question after loading | The first real answer took up to 20 s |
| Rule: the search that states the requested value is used | All three models chose the list of calls for "last call" |
| Instruction P3 with clearer reasons for refusing | Wrong reasons in the development part |
| Every lead shows its rule with the limits used, and what to check next | Asked for in the task |
| Tamil answers no longer contain the English word "with" | Found in the real window |

## 5. Difference to the task text

| Task text | Here | Reason |
|---|---|---|
| Ollama at `http://127.0.0.1:11434` | Own Ollama process on a free port of 127.0.0.1 | Approved decision D1: the program can switch online functions off and check version and model |
| Explanation by the model | Written by code | Approved decision D2: no invented sentence can appear |
| Streaming | Used inside, only to stop early. The window shows real progress steps | An unchecked answer must never appear bit by bit |

## 6. Known limits

- One question at a time on one computer.
- "Whom did he call most?" in Tamil was searched over calls made **and** received. The screen says so, but outgoing calls alone would have been the better search.
- A follow-up uses only the last search, not the whole conversation.
- Tamil written in English letters is answered in English, unless the officer selects Tamil under "Answer in".
