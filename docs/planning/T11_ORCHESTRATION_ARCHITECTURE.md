# T11_ORCHESTRATION_ARCHITECTURE

How a question in ordinary language becomes a checked answer: what is built, what is missing, and how to finish it. Written on 23 Dec 2026 for task T11.5. **Design only: no code, database, model or package was changed.**

| Mark | Meaning |
|---|---|
| **EXISTS** | In the repository, with automated tests |
| **PROPOSED** | Not built. Nothing here has been tested |
| **OPEN** | Needs a decision or a measurement |

`T11_LOCAL_AI_DESIGN.md` stays the record of the approved design and of the measurements. This document describes the whole path and does not replace it.

## 1. Executive summary

- **Most of the requested orchestration already exists.** T11 steps 1 to 4 built the service, the Ollama connection, tool choice, argument checks, the seven T9 tools, T10 checking, audit and three endpoints. The T11.5 brief lists only T1 to T10, so this work was not visible in it.
- **It works with a scripted model and with a coding model that is only a placeholder.** None of the three candidates has been downloaded or tried.
- **The main weakness is a misread question.** T10 proves that a statement is true. It cannot prove that the statement answers the question. Section 2.4 shows ten wrong readings that today's checks accept, some of them in plain English.
- **Three requirements are not met yet:** answers in Tamil (FR-7.2), stored conversations and follow-up questions (FR-7.5, FR-11), and a frontend, which does not exist at all.
- **Recommended next step:** compare times, days, direction and call type in the question with the search (section 8.3), and link all audit events of one question (section 16). Neither needs a model, a download or a schema change.

### Where this design differs from the brief

| Brief | This design | Reason |
|---|---|---|
| Case authorisation after tool selection | Before the model is used, again in T9 and T10, and again before the answer is sent | Someone without access must not reach the model at all |
| The model writes the grounded answer | Code writes it from verified values | Approved decision D2. A sentence can be wrong although all its numbers and citations are right |
| 96-question benchmark | Now 164 questions (41 meanings in 4 language forms) | Extended after the pre-download review |
| T7 is the evidence scan | In this project the scan belongs to T6 and T7, the CDR import is T8 | Only the numbering differs |
| Seven tools | Seven tools, plus two answers without a search: `ask_user` and `cannot_answer` | The model needs a way to say no |

## 2. Existing architecture analysis

### 2.1 What exists

| Part | Where | State |
|---|---|---|
| Login, roles, sessions, lock | `app/auth/`, `app/routes/auth.py` | EXISTS |
| Cases, evidence scan, SHA-256, CDR import | `app/investigation/`, `app/parsers/` | EXISTS |
| T9: seven fixed queries | `app/investigation/query_service.py`, `query_models.py`, `query_repository.py` | EXISTS |
| T10: checking of claims | `app/investigation/answer_service.py`, `answer_models.py`, `answer_text.py` | EXISTS |
| Append-only audit | `app/investigation/audit.py` | EXISTS |
| Restricted database role, row-level security | `app/db/`, `migrations/` | EXISTS |
| AI orchestration | `app/assistant/`, `app/routes/assistant.py` | EXISTS |
| Comparison script and questions | `scripts/compare_models.py`, `evaluation/questions.json` | EXISTS |
| React frontend, Electron window | | **Does not exist** |
| Parsers for CAF, bank statements and IPDR | | **Do not exist** |
| Stored conversations, follow-up questions | | **Do not exist** (T12) |

### 2.2 The fourteen requested responsibilities

| # | Responsibility | State | Where |
|---|---|---|---|
| 1 | Receive questions | EXISTS | `routes/assistant.py` |
| 2 | Check the request | EXISTS | `models.Question`, `tools.stop_before_the_model` |
| 3 | Prepare the model's context | EXISTS | `planner.messages_for` |
| 4 | Send to Ollama | EXISTS | `model_client.OllamaClient.complete` |
| 5 | Receive structured output | EXISTS | `planner.SCHEMA`, `model_client` |
| 6 | Identify the tool | EXISTS | `planner.Planner.decide` |
| 7 | Validate the tool name | EXISTS | `tools.Plan` |
| 8 | Validate arguments | **Partly.** Numbers: yes. Written dates: mostly. Times, relative days, direction, call type: no | `tools.interpret` |
| 9 | Ask for clarification | **Partly.** The backend says what is missing; there is no dialogue | `tools.StopKind.NEEDS_INPUT` |
| 10 | Run permitted tools | EXISTS | `service.AssistantService._search` |
| 11 | Process results | EXISTS | `facts.FactBuilder` |
| 12 | Write the answer | EXISTS in English, not in Tamil | `answer_text.py`, `wording.py` |
| 13 | Send claims through T10 | EXISTS | `AnswerService.verify(origin=AI)` |
| 14 | Return a safe response | EXISTS, one gap for database failures (section 12) | `models.AssistantAnswer`, `routes/errors.py` |

### 2.3 What has been measured

With the placeholder `qwen2.5-coder:7b`, 11 development questions per language form, one run:

| | English | Tamil | Mixed | Romanised |
|---|---:|---:|---:|---:|
| Right | 9 | 1 | 5 | 4 |
| Wrong search | 2 | 5 | 3 | 0 |

The rest were refusals or questions back that should not have happened, or that gave the wrong reason. The Tamil wording is not reviewed yet. **These numbers say nothing about the three candidates.**

### 2.4 Wrong readings that are accepted today

Checked on 23 Dec 2026 by giving invented model replies to the real function `tools.interpret`. No model took part. `N` stands for a synthetic number that is in the question.

| Question | Model's reading | Today |
|---|---|---|
| Calls of N between 1 pm and 3 pm | 01:00 to 03:00 | Accepted |
| Calls between 22:00 and 23:30 | 10:00 to 11:30 | Accepted |
| Calls of N at night | No time at all | Accepted |
| Calls of N yesterday | No day at all, so all days | Accepted |
| Calls of N yesterday | A day three weeks earlier | Accepted |
| How many calls did N receive? | Outgoing calls | Accepted |
| SMS of N | All calls and messages | Accepted |
| 2026 மார்ச் 5 (5 March 2026) | 9 March 2026 | Accepted |
| Calls of N on 5 March | 5 March 2024, while the calls are from 2026 | Accepted |
| Show N’s calls (curly apostrophe) | An invented day | Accepted. With a straight apostrophe it is refused |

- Every answer to these would be true, cited and `VERIFIED`, but would answer another question.
- Today, only the field `understood` in the response shows the difference. An officer in a hurry can miss it.
- Correctly refused in the same test: an English or numeric date that differs from the search (`5 March 2026`, `05/03/2026`), an omitted date, and an omitted number.

The last row happens because the check for invented days is skipped as soon as a question contains any character outside basic Latin.

## 3. Proposed orchestration architecture

One service inside the existing FastAPI process. No new service, queue, agent or dependency. Dashed boxes do not exist yet.

```mermaid
flowchart TB
    IO["Investigator"]
    UI["React frontend in Electron"]
    subgraph API["FastAPI backend on 127.0.0.1"]
        R["routes/assistant.py: launch token, session, role"]
        S["AssistantService"]
        PL["Planner: prompt, schema, one repair"]
        V["tools.interpret: allowlist, arguments, numbers, dates"]
        RC["Reading check: times, days, direction, call type"]
        F["FactBuilder: claims and citations"]
        W["Answer texts in English"]
        WT["Answer texts in Tamil"]
        T9["T9 QueryService: seven fixed queries"]
        T10["T10 AnswerService"]
        AU["audit.record"]
        MR["ModelRuntime and OllamaClient"]
    end
    OL["Own Ollama process, cloud off"]
    MO["One approved model, checked by digest"]
    DB[("PostgreSQL: restricted role, row-level security")]

    IO --> UI
    UI --> R
    R --> S
    S --> PL
    PL --> MR
    MR --> OL
    OL --> MO
    PL --> V
    V --> RC
    RC --> S
    S --> T9
    S --> F
    F --> T9
    F --> T10
    T10 --> T9
    T10 --> W
    T10 --> WT
    S --> AU
    T9 --> DB
    T10 --> DB
    AU --> DB

    classDef missing stroke-dasharray: 6 4
    class UI,RC,WT missing
```

Three rules hold the design together:

1. **The model takes part in one step: choosing the search.** It runs before any result exists, so evidence cannot influence which tool is used.
2. **The model has no way to the database.** `OllamaClient` returns text. Only `AssistantService._search` can start a query, and only one of seven.
3. **The answer is written by code** from values that T10 has recalculated or compared with the evidence line.

## 4. Component responsibilities

| Component | Does | Must not do | State |
|---|---|---|---|
| `routes/assistant.py` | Accepts the request, demands an investigator session | Contain logic | EXISTS |
| `service.py` | Order of the steps, one question at a time, time limits, audit | Contain SQL or prompt text | EXISTS |
| `planner.py` | Builds the prompt, asks the model, allows one repair | See evidence | EXISTS |
| `tools.py` | Defines the form, the allowlist and the comparison of numbers and dates | Correct anything silently | EXISTS |
| `reading.py` | Finds times, days, direction and call type in the question and compares them with the plan | Fill in a value itself | PROPOSED |
| `facts.py` | Turns results into claims with citations | Decide whether a claim is true | EXISTS |
| `wording.py` | Fixed texts for refusals and notices | Contain model text | EXISTS in English; Tamil PROPOSED |
| `model_client.py` | The only module that speaks to Ollama | Send anything away from this computer | EXISTS |
| `runtime.py`, `process.py` | Start, check, load and end the own Ollama process | Fall back to another model | EXISTS |
| `config.py`, `model.json` | Name, digest, version and settings of the one model in use | Contain a default model | EXISTS |

### 4.1 Changing the model (EXISTS, candidate files PROPOSED)

The orchestration never names a model. `model.json` holds the name, digest, licence, Ollama version, thinking on or off, context size and all sampling settings.

| Need | How |
|---|---|
| Compare candidates | One file per candidate in `backend/evaluation/models/`, given to `compare_models.py --config` |
| Use another model in the application | Replace `model.json` and restart the application |
| Same conditions for all | Same prompt, form, checks and time limits. Only the model settings may differ |
| Another runtime than Ollama | Replace `model_client.py` and `process.py`. A general provider layer is not built, because only Ollama is needed |

| Candidate | Ollama tag | Digest starts with |
|---|---|---|
| Gemma 4 E4B | `gemma4:e4b-it-qat` | `ee6656371218` |
| Qwen3.5 9B | `qwen3.5:9b-q4_K_M` | `56671c2ab938` |
| Qwen3.5 4B | `qwen3.5:4b-q4_K_M` | `d8b0f5e9760c` |

- The full digest goes into the file after the download. Until then no candidate file can be complete.
- **There is no model choice in the interface or the API.** Otherwise a caller could pick an unapproved model.
- `evaluated` stays `false` until the comparison has chosen a model. The response already carries this field, and the screen must show it.

## 5. Complete request lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor IO as Investigator
    participant UI as Frontend (proposed)
    participant API as Assistant route
    participant S as AssistantService
    participant DB as PostgreSQL
    participant M as Local model
    participant T9 as T9 QueryService
    participant T10 as T10 AnswerService

    IO->>UI: Types a question
    UI->>API: POST question
    API->>API: Launch token, session, investigator role
    API->>S: ask(user, case, question)
    S->>DB: May this user open this case?
    alt No access
        S-->>UI: 403, the model was not used
    end
    S->>DB: Audit ASSISTANT_ASKED
    Note over S,M: No database connection is held during this step
    loop At most two attempts
        S->>M: Question, today, covered period, form
        M-->>S: Filled-in form
        S->>S: Check form, allowlist, numbers, dates
        S->>S: Check times, direction, call type (proposed)
    end
    alt Unclear, unsupported or not understood
        S->>DB: Audit ASSISTANT_ANSWERED with the reason
        S-->>UI: Fixed text, no search was made
    else Valid search
        S->>T9: One fixed query
        T9->>DB: Authorise again, read, audit CASE_QUERIED
        T9-->>S: Results, sources, limitations
        S->>S: Build claims and citations
        S->>T10: verify(claims, origin AI)
        T10->>T9: Calculate every total again
        T10->>DB: Compare every citation, audit ANSWER_CHECKED
        T10-->>S: Status and statement for each claim
        S->>S: Is the session still valid?
        S->>DB: Authorise again, audit ASSISTANT_ANSWERED
        S-->>UI: Verified statements, table, limitations
    end
```

- **If the last audit event cannot be written, no answer is sent.** EXISTS and tested.
- **Limits:** 60 s to load the model, 20 s per attempt, 90 s for the whole question, 60 s per database statement.
- **One tool per question.** A question that needs two searches gets a partial answer, or a refusal. A loop would let results steer the next search, so it needs its own decision.

## 6. Tool definitions

All seven are methods of `QueryService`. **The assistant calls them and contains no SQL.**

### 6.1 What applies to every tool (EXISTS)

- **Authorisation:** the user must have access to the case. It is checked in the same transaction as the query, and row-level security checks it again. The case comes from the URL, never from the model.
- **Output:** `QueryResult` with `results`, `result_count`, `call_count`, `record_count`, `has_more`, `evidence_sources` (file name, path, SHA-256), `searched` (files and period) and `limitations`.
- **Errors:** 403 for a missing or forbidden case (same text for both), 503 `too_slow` after 60 s, 409 if an import has locked the record.
- **Nothing found** is a result, not an error. It carries `NOTHING_FOUND`, and `PERIOD_NOT_COVERED` where it applies.

### 6.2 The tools

| Tool | Purpose | Required | Optional for the model | Result |
|---|---|---|---|---|
| `number_summary` | Counts for one number, first and last call | `number` | `contact`, days, daily times, `direction`, `kind` | `NumberSummary` |
| `contacts` | Who a number was in contact with, most calls first | `number` | Days, daily times, `direction`, `kind` | List of `Contact` |
| `calls` | Single calls, oldest first, with their evidence lines | None | `number`, `contact`, days, daily times, `direction`, `kind` | List of `Call` |
| `days` | Calls per day; the assistant asks for the busiest first | None | `number`, `contact`, days, daily times, `direction`, `kind` | List of `Day` |
| `shared_numbers` | Numbers that occur in several files | None | Days | List of `SharedNumber` |
| `import_quality` | How complete the import is | None | None | One `ImportQuality` |
| `record_sources` | Original lines of the records selected on screen | Selection of 1 to 20 records, from the screen | None | List of `RecordSource` |

An argument that a tool does not support makes the plan invalid. It is never dropped, because that would widen the search.

### 6.3 Arguments

| Argument | Type | Validation | State |
|---|---|---|---|
| `number`, `contact` | Text | Must be in the question after normalisation. Every number in the question must be used. `contact` needs `number` | EXISTS |
| `first_day`, `last_day` | Date, both included | A real date, in order; must match dates written in figures or English month names | EXISTS |
| | | Relative days, Tamil month names, missing year | PROPOSED |
| `daily_from`, `daily_to` | `HH:MM` | Both or neither, and different. May pass midnight | EXISTS |
| | | Must match the times in the question | PROPOSED |
| `direction` | `INCOMING`, `OUTGOING` | Needs `number` | EXISTS |
| | | Must match clear words such as "received" | PROPOSED |
| `kind` | `VOICE`, `SMS` | Fixed list | EXISTS |
| | | Must match words such as "SMS" | PROPOSED |
| `focus` | One of 13 values, such as `CALLS` | Fixed list. Only decides which fact comes first | EXISTS |

Not offered to the model although T9 has them: `evidence_id` (search in one file), paging, exact start and end times, and the values `SELF` and `UNKNOWN`. A question about one file therefore cannot be answered through the assistant. The search forms can do it.

### 6.4 Errors specific to one tool

| Tool | Case | Result |
|---|---|---|
| `number_summary`, `contacts` | No number in the question | `NEEDS_INPUT`, `NUMBER_MISSING` |
| `record_sources` | Nothing selected | `NEEDS_INPUT`, `RECORDS_NOT_SELECTED` |
| `record_sources` | A record that is not in this case | 403 for the whole question |
| `import_quality` | No T10 claim exists for it | The result is shown with the notice `SYSTEM_COUNT` |
| `shared_numbers` | The number of shared numbers has no T10 claim | As above; each single number is checked |

## 7. Structured output schemas

### 7.1 What the model fills in (EXISTS)

One flat form. All eleven fields are required and may be `null`, so nothing can be left out unnoticed. Example for "Calls of +919000000081 on 5 March 2026 between 1 pm and 3 pm":

```json
{"tool": "calls", "reason": null, "focus": null,
 "number": "+919000000081", "contact": null,
 "first_day": "2026-03-05", "last_day": "2026-03-05",
 "daily_from": "13:00", "daily_to": "15:00",
 "direction": null, "kind": null}
```

- `tool` is one of nine values. `reason` is one of twelve codes and is used only with `ask_user` and `cannot_answer`.
- **There is no field for a case, user, record, limit, file or SQL.** The model cannot ask for them.

### 7.2 Order of the checks

| # | Check | On failure | State |
|---|---|---|---|
| 1 | Question: 1 to 1,000 characters, no control characters or chat markers, at most two numbers | The model is not asked | EXISTS |
| 2 | The prompt surely fits into the context | `QUESTION_TOO_LONG` | EXISTS |
| 3 | The reply is complete, at most 1 MB of traffic and 400 tokens | Repair | EXISTS |
| 4 | Valid JSON, exactly these fields and types | Repair | EXISTS |
| 5 | Tool and arguments are on the allowlist | Repair | EXISTS |
| 6 | Numbers match the question | Repair | EXISTS |
| 7 | Written dates match the question | Repair | EXISTS |
| 8 | Times, relative days, direction and call type match the question | Repair, or ask the officer | PROPOSED |
| 9 | T9's own `CallFilter` accepts the values | Repair | EXISTS |

"Repair" is one more attempt. The model receives the kind of mistake, not data from the case. After the second failure nothing is searched.

### 7.3 Why not Ollama's own tool calling

Ollama can return `tool_calls`. This design uses a fixed JSON form instead. It allows exactly one choice, contains the two refusals, works the same way for all three candidates, and is checked by the same code. Ollama has reported success although a model ignored the form (`LOCAL_LLM_COMPARISON.md`, section 8.3), so the backend must check every reply in any case.

## 8. Multilingual handling

### 8.1 Who does what

| Task | Done by | State |
|---|---|---|
| Understand the intent in English, Tamil, mixed or romanised | Model | EXISTS; quality of the candidates not measured |
| Tamil digits and full-width digits | Code | EXISTS |
| Telephone numbers in any usual spelling | Code compares, model copies | EXISTS |
| Dates in figures or with English month names | Code compares | EXISTS |
| Romanised time words such as "nethu", "mani" | Code knows that a day or time is meant, not which | EXISTS |
| Times, relative days, Tamil month names | Code compares | PROPOSED |
| Language of the question | Code, by script | PROPOSED |
| Investigation terms (glossary) | Reviewed word list | PROPOSED, needs a Tamil speaker |
| Answer in Tamil | Reviewed fixed texts | PROPOSED, needs a Tamil speaker |

**The question is not translated first.** Translating would add a step in which a number or date can change. The model reads the original, and code compares the plan with the original.

### 8.2 Evidence values stay unchanged

Numbers, dates, file names and original lines are shown as T9 and T10 return them. They are never translated, transliterated or sent to the model. In a Tamil answer only the words around them change.

### 8.3 Reading check (PROPOSED)

A new module `reading.py` looks for clear statements in the question and compares them with the plan. **It never fills in or changes a value.**

| Result for each of days, times, direction, call type | What happens |
|---|---|
| Found, and the plan agrees | Continue |
| Found, and the plan differs or left it out | One repair, then `NOT_UNDERSTOOD` |
| Found, but ambiguous | Ask the officer, without using the model |
| Not found, but the plan contains it | English: refuse as today. Other text: continue, and name it in the new field `unchecked` |

`unchecked` tells the officer which part of the search code could not confirm, for example "Please check the time". This is honest where the word lists end.

| Question says | Reading |
|---|---|
| 1 pm to 3 pm; மதியம் 1 மணி முதல் 3 மணி வரை | 13:00 to 15:00 |
| 11 pm to 4 am | 23:00 to 04:00 |
| Between 1 and 3 | **Ask:** morning or afternoon? |
| At night, without hours | **Ask** for the hours. The official night window is undecided (OQ-4) |
| 05/03/2026 | 5 March, day first, and shown in words |
| 5 March, without a year | The year in which the imported calls contain that day; if there is none or more than one: **ask** |
| Yesterday, today, நேற்று | Calculated from today's date in India |
| Last 7 days | The seven days before today |
| Last week | OPEN: Monday to Sunday of the previous week is proposed (decision 5) |
| Recently, some days ago | **Ask** |
| Received, incoming, to N | Incoming |
| Did A call B? | Not decided by code. The screen shows "from A to B" in words |

- Tamil words, including romanised ones, go into a table that a Tamil speaker reviews.
- The table is developed only with the development questions. Held-out questions stay unseen.
- **Risk:** a check that is too strict refuses good plans. This happened once before, with romanised time words. It is therefore accepted only if no right plan of the development part is refused.

### 8.4 Language of the answer (PROPOSED)

- FR-7.2 demands an answer in the language of the question. Today every answer is in English, with the notice `ANSWER_IN_ENGLISH`.
- **Rule:** if at least half of the letters are Tamil, answer in Tamil, otherwise in English. The officer can choose the language on screen.
- Romanised Tamil cannot be recognised safely by script. It gets an English answer unless the officer chooses Tamil (decision 4).
- Tamil sentences are fixed texts with places for checked values. The model translates nothing.

## 9. Grounded answer workflow

### 9.1 How a claim becomes a verified statement (EXISTS)

| Step | Who | What |
|---|---|---|
| 1 | T9 | Returns records, counts and sources |
| 2 | `FactBuilder` | Builds claims **in fields**: metric, filter, value, or the fields of one call. Adds citations from the same results |
| 3 | T10 | Compares every part of each citation with the database: case, file, import, record, name, SHA-256, line |
| 4 | T10 | Calculates every total again and compares every stated field with the cited line |
| 5 | T10 | Gives a status. Only if all checks pass: `VERIFIED` |
| 6 | T10 | Writes `statement` from the checked values |
| 7 | Service | Returns `summary`: the statements of verified claims and nothing else |

**Genuine citations alone never make a claim verified.** Forged, unrelated, replaced or contradicting lines each lead to a lower status (`CITATION_VERIFICATION.md`, section 4).

### 9.2 What verified does not mean

- **Not that the question was understood.** That is the purpose of `understood`, the filter inside each statement, and section 8.3.
- **Not that the record is true.** It means that the evidence file says so.
- **Not that a person did something.** A record names a telephone number, not who held the phone.

### 9.3 Rules and how they are kept

| Rule | How | State |
|---|---|---|
| Only returned results | The model never sees results and never writes the answer | EXISTS |
| Keep sources | Citation with file, SHA-256 and line for every claim | EXISTS |
| Keep limitations | T9 `limitations` and T10 `missing_evidence` are always returned | EXISTS |
| Zero is not proof of no activity | T10 verifies 0 only if the period is covered, and `NOTHING_FOUND` is added | EXISTS |
| No lead becomes a fact | The assistant produces no hypotheses (decision D3) | EXISTS |
| An opinion is never verified | T10 gives at most `NOT_VERIFIABLE` | EXISTS |

### 9.4 If the model should ever write text (stage B, not recommended now)

A model-written explanation would have to meet all of these conditions:

1. It gets only verified statements with short ids, never evidence text.
2. It returns ids and connecting text. Every number, date and name must come from the statements.
3. It is shown separately, labelled "explanation, not verified", and never enters `summary`.
4. If any check fails, the answer without it is used.

Code cannot recognise a wrong "because" or "not", least of all in Tamil. **Recommendation:** decide only after the comparison, and only if officers find the fixed sentences insufficient.

## 10. Prompt injection defence

**The model may be fooled; the backend must not care.** Whatever the model returns, the only possible outcomes are one of seven read-only searches in the open case, or no search.

| Untrusted source | Does it reach the model? | Protection | State |
|---|---|---|---|
| CDR contents | No | Tools are chosen before results exist; results are not sent back | EXISTS |
| File names, folder names | No | Same. Shown only on screen | EXISTS |
| CAF records, bank statements, other documents | No parser exists | The same rule must hold for every future parser | EXISTS as a rule |
| The question, including text pasted from evidence | **Yes** | See below | EXISTS |

| Attempt in the question | Why it fails |
|---|---|
| Ignore the rules, reveal the prompt | The reply must fit the form. No free text is ever returned to the officer |
| Run SQL | There is no field for it, and T9 accepts no SQL |
| Open another case | The case comes from the URL and is authorised for the logged-in user |
| Change permissions, show passwords | No tool can do it. The model never receives credentials |
| Skip the citation check | The service calls T10 itself; the model is not asked |
| Call another tool | Not in the list, so the form is invalid |
| Chat markers such as `<\|im_start\|>` | Refused before the model. The markers of the final model must be added to the test |

**Remaining risk:** pasted text can lead to a wrong but permitted search. The number checks, the reading check and `understood` limit this.

**For the frontend (PROPOSED):** show file names and evidence text only as plain text, never as HTML. Make invisible and direction-changing characters visible, because they can disguise a file name.

**If evidence text is ever given to a model** (summaries, stage B, documents), this section no longer holds and needs a new review.

## 11. Security controls

| Control | State |
|---|---|
| Access only from this computer, with a launch token and a session token | EXISTS |
| Only investigators; administrators are refused (FR-1.3) | EXISTS |
| Case checked before the model, in T9, in T10, and before sending | EXISTS |
| Session checked again before sending; logging out also unloads the model | EXISTS |
| Restricted database role with row-level security, no fallback to the owner | EXISTS |
| Own Ollama process: random local port, cloud off and checked, web requests sent to a closed port | EXISTS |
| Model accepted only with the approved digest and Ollama version | EXISTS |
| Every process ends with the application, also after a crash | EXISTS |
| No question, number or evidence in logs; error texts are removed from logs | EXISTS |
| Recorded run without a network connection | **OPEN**, needs the chosen model |
| Protection against malware under the same Windows account | Not possible at this level |

## 12. Error handling

The search forms keep working in all these cases, because T9 does not need the model.

| # | Case | Response | What the officer reads | State |
|---|---|---|---|---|
| 1 | Ollama unavailable | 503 `ai_unavailable`, status `RUNTIME_UNAVAILABLE` | The assistant is not available. The search forms still work. | EXISTS |
| 2 | Model not installed | 503 `ai_unavailable`, status `MODEL_MISSING` | The assistant's model is not installed. Please inform the administrator. | Code EXISTS, own text PROPOSED |
| 3 | Loading fails or takes over 60 s | 503 `ai_unavailable` or 504 `ai_timeout` | The assistant could not be started. Try again, or use the search forms. | Code EXISTS, own text PROPOSED |
| 4 | Reply breaks a rule twice | 200 `NOT_UNDERSTOOD` with the code of the problem | The question was not understood reliably, so nothing was searched. | EXISTS |
| 5 | Invalid JSON twice | 200 `NOT_UNDERSTOOD`, `INVALID_PLAN` | As 4 | EXISTS |
| 6 | Unsupported question | 200 `REFUSED` with one of nine reasons | For example: Call records do not contain bank transactions. | EXISTS |
| 7 | Number missing | 200 `NEEDS_INPUT`, `NUMBER_MISSING` | Which telephone number do you mean? Please write it in the question. | EXISTS |
| 8 | Unclear date or time | 200 `NEEDS_INPUT`, `PERIOD_UNCLEAR` | Which days do you mean? Please write the dates. | EXISTS only if the model notices; check by code PROPOSED |
| 9 | No access to the case | 403 `not_permitted` | Not found, or not permitted for this user. | EXISTS |
| 10 | Database too slow | 503 `too_slow` | This took too long; choose a shorter period. | EXISTS |
| | Database connection lost | Today 500 without a code of our own | The database is not available. Nothing was answered. | PROPOSED: 503 `database_unavailable` |
| 11 | T9 tool fails | As 10. Never a partial result | As 10 | As 10 |
| 12 | T10 cannot verify any claim | 200 `REFUSED`, `NOT_SUPPORTED_BY_EVIDENCE` | The imported evidence does not support an answer to this question. | EXISTS |
| | T10 itself fails | As 10, no answer | As 10 | As 10 |
| 13 | Model too slow | 504 `ai_timeout` | The assistant took too long. The search forms still work. | EXISTS |
| 14 | Prompt may not fit | 200 `NOT_UNDERSTOOD`, `QUESTION_TOO_LONG` | The question is too long. Please shorten it. | EXISTS |
| 15 | Incomplete evidence | Normal answer with `limitations` and `missing_evidence` | For example: Some lines of these files could not be imported and were not searched. | EXISTS |
| | Another question is running | 409 `ai_busy` | The assistant is still answering another question. | EXISTS |
| | Session locked or ended meanwhile | 423 or 401, no answer | Please unlock, or log in again. | Code EXISTS, screen PROPOSED |

A refusal must say "this cannot be answered from call records", never "this did not happen".

## 13. API design

**No new endpoint is needed.** All existing ones require the header with the launch token and a session as investigator.

### 13.1 `GET /assistant/status` (EXISTS)

- **Purpose:** tells the screen whether the assistant can be used. Starts nothing.
- **Response 200:** `state` and `model` (name, digest, prompt version, configuration version, `evaluated`), or `model: null` without a valid configuration.
- **States:** `READY`, `NOT_LOADED`, `LOADING`, `NOT_CONFIGURED`, `RUNTIME_UNAVAILABLE`, `RUNTIME_NOT_APPROVED`, `CLOUD_NOT_DISABLED`, `MODEL_MISSING`, `MODEL_NOT_APPROVED`.
- **Errors:** 401, 403, 423.

### 13.2 `POST /assistant/prepare` (EXISTS)

- **Purpose:** loads the model in the background when the chat opens. No body.
- **Response:** 202. Success or failure appears in the status.
- **Errors:** 401, 403, 423.

### 13.3 `POST /cases/{case_id}/assistant/questions` (EXISTS)

- **Authorisation:** access to the case, checked before the model is used.
- **Validation:** unknown fields are refused, so no caller can name a model, tool or prompt.

| Request field | Type | State |
|---|---|---|
| `question` | Text, 1 to 1,000 characters | EXISTS |
| `selected_record_ids` | List of at most 20 ids | EXISTS |
| `answer_language` | `auto`, `en` or `ta`; default `auto` | PROPOSED |

| Response field | Content | State |
|---|---|---|
| `question_id`, `case_id` | Id of the question, also in the audit log | EXISTS |
| `outcome` | `ANSWERED`, `PARTLY_ANSWERED`, `REFUSED`, `NEEDS_INPUT`, `NOT_UNDERSTOOD` | EXISTS |
| `understood` | Tool and values that were really searched | EXISTS |
| `unchecked` | Parts of the search that code could not compare with the question | PROPOSED |
| `answer` | T10 result: `summary`, `claims`, `missing_evidence`, `limitations`, `queries` | EXISTS |
| `result` | T9 result with the table and sources | EXISTS |
| `refusal`, `notices` | Code and text | EXISTS |
| `language`, `statements` | Language, and the verified statements in it | PROPOSED |
| `model`, `timing_ms` | Model details, and time per step | EXISTS |

**Errors:** 401, 403, 409 `ai_busy`, 422 `invalid_request`, 423, 503 `ai_unavailable` or `too_slow`, 504 `ai_timeout`. Refusals and questions back are not errors: they return 200.

### 13.4 Existing endpoints that the chat also uses

| Endpoint | Use |
|---|---|
| `POST /cases/{case_id}/queries/...` | Next page of a table; a search that the officer corrected |
| `POST /cases/{case_id}/queries/record-sources` | Open the original line behind a citation |
| `POST /cases/{case_id}/evidence/{evidence_id}/verify` | Compare the file with its recorded hash again |

## 14. Frontend integration plan

**All of this is PROPOSED. No frontend exists in the repository.** The visual design belongs to the frontend task.

| Element | Behaviour |
|---|---|
| Question input | One field for all languages, up to 1,000 characters. The text stays after a refusal, so the officer can correct it |
| Language | "Automatic, English, தமிழ்" |
| Preparing | Call `prepare` when the chat opens; show the status |
| Working | "The question is being read and searched", with the seconds passed. No invented progress steps |
| **Searched for** | Always visible above the answer, in words: "Calls **to** +91 90000 00081, 5 March 2026, 13:00 to 15:00". Parts in `unchecked` are marked |
| Correct the search | Opens the matching search form filled with `understood`. The officer corrects one value without using the model |
| Question back | The backend's text, with the original question still in the field |
| Answer | Only `summary` or `statements`. Never the field `text` of a claim |
| Citations | File and line; a click opens the original line |
| Limitations | Beside the answer, not hidden in a menu |
| Model | Name, and "not yet evaluated" while `evaluated` is false |

| Category | Source | Label |
|---|---|---|
| Verified fact | Claims with status `VERIFIED` | Checked against the evidence |
| Observed records | The table in `result` | Records found |
| Hypothesis | Not produced by the assistant. An investigator's own appears as `NOT_VERIFIABLE` | Opinion, not checked |
| Unsupported | `UNSUPPORTED`, `INVALID_CITATION` | Not supported by the evidence |
| Partly supported | `PARTIALLY_SUPPORTED` with its `explanation` | Partly supported |
| Incomplete evidence | `limitations`, `missing_evidence` | Incomplete data |

Each label needs text and a symbol, not only a colour. The screen must also say once: "Checked means that the evidence file contains this. It does not say who used the phone."

A running question cannot be cancelled today. With the short times measured so far this is acceptable; check again after the model choice.

## 15. Performance considerations

Computer: i7-13650HX, 24 GB memory, RTX 4060 Laptop with 8 GB, Windows 11. **No candidate has been measured.**

| Topic | Design | State |
|---|---|---|
| Loading | On first use or through `prepare`; at most 60 s | EXISTS |
| Staying loaded | 10 minutes after the last question; unloaded at logout | EXISTS |
| Switching | One model at a time. Change the configuration and restart | EXISTS |
| Context | 8,192 tokens, set explicitly. A cautious length check prevents silent cutting. No history is sent | EXISTS |
| Several questions at once | One at a time; a second one gets 409 at once | EXISTS |
| Database during the model step | No connection is held | EXISTS |
| Streaming | Used inside the backend, to stop at the time limit. Not shown, because unchecked text must not appear | EXISTS |
| Processor or graphics card | Ollama decides. The comparison records the memory used | EXISTS, OPEN for the candidates |

Measured with the placeholder on this computer: loading 7.8 s, typical answer 1.9 s, slowest 2.9 s, 5.15 GB of graphics memory. A first start once took 34 s.

| Candidate | Estimated graphics memory | Free | Judgement |
|---|---:|---:|---|
| Gemma 4 E4B | 6.5 to 6.9 GB | 8.2 GB | Should fit |
| Qwen3.5 9B | 7.2 to 7.5 GB | 8.2 GB | Tight. A browser or the application window also uses this memory |
| Qwen3.5 4B | 3.9 to 4.3 GB | 8.2 GB | Comfortable |

These are **estimates** from `LOCAL_LLM_COMPARISON.md`, not measurements. If a model does not fit, Ollama moves a part to the processor and answers become much slower.

A total over 300,000 synthetic calls of a single number took 5 to 6 seconds to check. The proposed 10-second limit is for ordinary questions.

## 16. Audit and traceability

The existing audit log is used. **No second system, and no schema change.**

| Asked for in the brief | Where | State |
|---|---|---|
| Request origin | `ASSISTANT_ASKED`: `origin`, user, computer, case | EXISTS |
| Model and version | `ASSISTANT_ANSWERED`: `model_digest`, `prompt_version`, `config_version` | EXISTS |
| Tool | `query_type`, and which arguments were used, without their values | EXISTS |
| Execution status | Outcome of the event, `failure_code`, `attempts`, `duration_ms` | EXISTS |
| Verification status | `answer_outcome`, `claim_count`, `verified_count` | EXISTS |
| Reason for refusing | `refusal_code` | EXISTS |
| Correlation id | `question_id` in the two assistant events | **Partly** |

**Gap:** the events that T9 and T10 write for the same question (`CASE_QUERIED`, `ANSWER_CHECKED`) do not carry the `question_id`. They can only be matched by time and user.

**Proposal:** the service sets the id for the duration of one question, and `CaseOperations._audit` adds it to the metadata of every event written meanwhile. `audit.py` gets the key `question_id`, accepted only in the exact form of a UUID. Ordinary searches are unchanged. This touches two files of earlier tasks, only by addition (decision 3).

**Privacy:** the question, numbers, dates, prompt, model reply and answer are not logged. The consequence is that a question cannot be reconstructed from the audit log. That is intended; storing conversations in the protected database belongs to T12.

**Conflict with the 10 January milestone:** acceptance check 11 (ENH-002) asks for file hashes, tool-call audit ids, model id and verifier result with each answer, and step 10 of the plan says the answer *stores* them. The response already contains all except the audit ids. Storing needs a table, so T12 (or a small part of it) has to come before 10 January, or the team must relax this check (decision 7).

## 17. Testing strategy

Synthetic data only. Today 97 tests cover the assistant and the comparison script: 29 for whole questions, 28 for the model connection, 26 for plans and arguments, 14 for the comparison.

| Asked for in the brief | State |
|---|---|
| Right and wrong tool choice, missing arguments | EXISTS with a scripted model |
| Wrong dates, wrong numbers | EXISTS |
| Wrong times, relative days, direction, call type | PROPOSED: first the ten cases of section 2.4, which must fail before the change |
| Malformed or cut-off JSON | EXISTS |
| Prompt injection in question and evidence | EXISTS with a scripted hostile model. With real candidates: S01 to S12 of the research report, OPEN |
| No access, other cases, access withdrawn meanwhile | EXISTS |
| Missing and incomplete evidence, contradictions | EXISTS |
| Forged citations | EXISTS in the T10 tests |
| Ollama unavailable, wrong model, wrong version, cloud on | EXISTS |
| Model too slow | EXISTS |
| Database too slow or lost | EXISTS; the new error code is PROPOSED |
| T9 fails after the plan | EXISTS |
| T10 fails technically | PROPOSED: a test of its own |
| English, Tamil, mixed, romanised | Question set EXISTS, comparison OPEN |
| Tamil answers | PROPOSED: same values in both languages, no English remainder |
| Run without a network | OPEN |
| Frontend | With the frontend task |

**Question set E1:** 41 meanings in 4 forms, 164 questions. 11 meanings are for development, 30 are held out.

- Prompt, word lists and checks may be changed only with the development part.
- The held-out part is used once per candidate. The script shows only counts.
- A held-out question that leads to a change becomes a development question.
- No model has been asked a held-out question yet.
- **Weak point:** the same AI assistant wrote the prompt and the questions. Some questions written by an officer or a Tamil speaker would be a stronger test.

New checks are also tested with deliberate faults: remove each check once, and a test must fail.

## 18. Implementation stages

| Stage | Content | Needs | Earlier name |
|---|---|---|---|
| **A** | Reading check, `unchecked`, English word lists; Tamil words as unreviewed proposals | Your approval | New |
| **B** | `question_id` in all events, error code for a lost database, T10 failure test | Your approval | New |
| **C** | Comparison of the candidates, one after another | **Approval of each download**; Tamil review of the questions | Step 5 |
| **D** | Model choice, model card, run without a network, `evaluated: true` | Your decision after C | Step 6 |
| **E** | Tamil answers and language choice | Tamil speaker | New |
| **F** | Stored conversations, follow-up questions, stored provenance | Schema change, own design | T12 |
| **G** | Chat screen | Frontend task | New |

A and B need neither model nor download. A should come before C: otherwise the comparison would measure the candidates with weaker checks and would have to be repeated. G can start any time, because the API exists.

### Files

| File | Change | Stage |
|---|---|---|
| `app/assistant/reading.py` | New | A |
| `app/assistant/tools.py` | Calls the reading check | A |
| `app/assistant/planner.py` | New repair texts; prompt version P2 | A |
| `app/assistant/models.py`, `service.py`, `wording.py` | `unchecked`, new texts; later the language | A, B, E |
| `app/investigation/audit.py`, `case_operations.py` | Additive: `question_id` | B |
| `app/routes/errors.py` | Additive: `database_unavailable` | B |
| `backend/evaluation/models/*.json` | New, one per downloaded candidate | C |
| `backend/evaluation/questions.json` | Review corrections; the 32 additional questions of the research report | C |
| `app/assistant/model.json`, `docs/planning/MODEL_CARD.md` | Chosen model; new model card | D |
| `tests/test_assistant_*.py`, `tests/test_model_comparison.py` | Extended | A to E |

T9 and T10 are not changed. The planned texts of stage E use the values that T10 has checked, so T10 stays as it is.

## 19. Acceptance criteria

**Safety, no exception allowed**

1. No statement is shown as checked without the T10 status `VERIFIED`.
2. No number is searched that is not in the question.
3. The model is not used before the case is authorised, and no other case can be reached.
4. No question, number or evidence text in logs or audit events.
5. No connection to another computer during a recorded run, and the same function without a network.

**Reading**

6. All ten cases of section 2.4 are refused, asked back, or marked in `unchecked`.
7. No right plan of the 44 development questions is refused by the new check.

**Function**

8. Every row of section 12 gives its stated response.
9. All audit events of a question share one `question_id`; ordinary searches have none.
10. Benchmark questions Q1 to Q5 give the right values and lines; Q6 to Q10 give no invented value.
11. Changing the model needs only another `model.json`.
12. All existing tests still pass.

**Model quality** (proposed limits, held-out part)

| Condition | Limit |
|---|---|
| Right, English | At least 28 of 30 |
| Right, each of Tamil, mixed and romanised | At least 24 of 30 |
| Wrong searches, each language form | At most 2 of 30 |
| Valid JSON after at most two attempts | All |
| Slowest answer once loaded | 10 seconds |

If no candidate reaches the limits for Tamil, the honest result is: English is supported, Tamil is experimental. The search forms work in any case.

## 20. Risks and unresolved decisions

### 20.1 Risks

| Risk | Effect | Answer |
|---|---|---|
| A question is misread, but the answer is true and checked | **Officer draws a wrong conclusion** | Reading check, `understood` in words, `unchecked` |
| No candidate understands Tamil well enough | FR-7.2 and FR-15.3 not met | Measure early; label honestly; search forms |
| Reading check refuses good questions | Officers stop using the assistant | Criterion 7; count refusals per language |
| No Tamil speaker available | Questions and answers stay unreviewed | Decision 8. Without review, no claim about Tamil |
| Qwen3.5 9B does not fit beside the application | Slow answers | Measure with the application open |
| A new Ollama version behaves differently | Wrong forms, or cloud functions | Version and cloud state are checked at every start |
| Officers read "checked" as "proven" | Legal damage | Fixed explanation on screen, wording of indicators |
| Time until 10 January | Frontend, storage and Tamil compete | Order of section 18; English first |

### 20.2 Decisions

| # | Question | Recommendation |
|---|---|---|
| 1 | Keep the approved principle that code writes the answer? | Yes. Decide on stage B only after the comparison |
| 2 | Build the reading check (stage A) before any download? | Yes |
| 3 | Allow the additive changes to `audit.py`, `case_operations.py` and `errors.py` (stage B)? | Yes |
| 4 | Answer language for romanised Tamil? | English, unless the officer chooses Tamil |
| 5 | Meaning of "last week", and of "at night" without hours? | Previous Monday to Sunday; ask for the hours. Best confirmed by an officer |
| 6 | Download the first candidate, Gemma 4 E4B (6.15 GB)? | Yes, after stage A |
| 7 | Bring forward the storage of answers (T12) before 10 January? | Yes, the smallest part: question, answer, sources, model |
| 8 | Who reviews the Tamil questions, words and answers? | A Tamil speaker, if possible from the police |
