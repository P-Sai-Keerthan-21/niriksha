# T11_LOCAL_AI_DESIGN

**Status, 23 Dec 2026: steps 1 to 4 of section 12 are implemented, with decisions D1 to D5 as recommended. Step 5 is prepared: questions and comparison script exist, but the Tamil has not been reviewed and no candidate has been downloaded. Steps 6 and 7 are planned only. No model has been chosen.** What was built and measured is in sections 16 and 17; sections 1 to 14 are the design as approved. Architecture v1.0, the official requirements and the database schema are unchanged. Serves FR-7.1 to FR-7.4, FR-14.2, FR-15.1, FR-15.4, FR-15.5, FR-15.9, ENH-001 and the audit part of ENH-002.

Words used here: a **plan** is the model's choice of one tool and its arguments. A **fact** is a T10 claim that code built from a T9 result.

## 1. What was found

### 1.1 Repository

- `QueryService` already offers the seven questions as fixed methods with checked parameters. No T9 change is needed.
- `AnswerService.verify(..., origin=Origin.AI)` is the T10 entry point for this task. It re-checks case access.
- `cite()` builds citations from T9 results, so the model never has to copy a UUID or a hash.
- **There is no frontend in the repository.** T11 can be built and tested without one, but step 9 of the prototype needs a chat screen.
- `model_registry` and `chat_messages` are only drafts in `DATABASE_DESIGN.md`. Without a schema change, T11 cannot store conversations.
- T10 has no claim type for import quality, or for how many numbers are shared (section 5.3).
- T10 writes its `statement` in English only. Tamil answers (FR-7.2) need reviewed Tamil sentence templates.

### 1.2 Ollama on the development computer (inspected and measured on 22 Dec 2026)

| Finding | Consequence |
|---|---|
| Version 0.40.19, started by its tray app, listening on 127.0.0.1:11434 only | Suitable for development |
| **Cloud features are enabled** (`/api/status` reports `disabled: false`) | Must be off and checked before any case data is sent |
| One model installed: `qwen2.5-coder:7b`, 4.7 GB, Apache 2.0 | A programming model. Good for building the connection, not chosen as the product's model |
| The interface has no login | Any program on the computer can use it, and any program could take its port |
| Loading took 19 s. The model used 4.8 GiB of the 8 GiB graphics memory with a context of 8,192 tokens | Load it when the chat opens, not at the first question |
| **A prompt longer than the context was silently cut, with HTTP 200** | The backend must check the length itself |
| An output that hits its length limit returns HTTP 200 with `done_reason: length` | Accept only `stop` |
| Unknown model: HTTP 404 | Easy to recognise |
| After the client disconnected, the next request took 0.7 s | Closing the connection appears to stop the work |
| Test questions did not appear in Ollama's server log at its default log level | Keep that level, and test it |

### 1.3 Can a model choose these tools?

A small probe: 15 questions (the 10 benchmark questions and 5 more), one run each, with `qwen2.5-coder:7b` at temperature 0.

| Output format | Valid JSON | Expected choice | Expected arguments | Median time |
|---|---|---|---|---|
| Nested, not described in the prompt | 15 of 15 | 1 of 15 | not measured | 0.7 s |
| Flat, not described | 15 of 15 | 11 of 15 | 6 of 9 | 2.2 s |
| Flat, with schema and four examples | 15 of 15 | 11 of 15 | 7 of 9 | 1.3 s |

What this shows, and what it does not:

- **A valid format says nothing about a right choice.** The nested format was always valid and almost always wrong.
- Without examples the model filled in values nobody had asked for, such as a direction or a period. With examples it mostly left them empty.
- With examples, the four misses were: listing calls instead of counting them (also a usable answer), calling a question about an uncovered day out of scope, searching without a number, and giving another refusal reason.
- Three repeats of four questions gave identical answers.
- This is a feasibility check on English questions, not a model evaluation. **Tamil was not tested.**

## 2. Architecture proposal

### 2.1 Does the proposed workflow fit Architecture v1.0?

Yes: one local model, fixed tools, a code verifier, everything on 127.0.0.1. Four refinements:

1. **Authorise first.** The case is checked before the model is used, and again by T9 and T10.
2. **One tool per question, planned before any result is seen.** There is no loop in which results lead to more tool calls. Evidence can therefore never influence which tool runs.
3. **Code builds the facts and citations; the model at most selects among them.** It never writes a number, a date or a citation as fact.
4. **The model gets no free text from evidence:** no file names, tower names or original lines.

```
Question (+ records selected on screen)
  1 code   authorise the case, check the length, normalise digits, audit ASSISTANT_ASKED
  2 MODEL  plan: one tool + arguments, or "cannot answer", or "number missing"
  3 code   validate the plan, compare its numbers with the question, build the T9 filter
  4 code   T9 QueryService runs the question
  5 code   build facts and citations from the result
  6 MODEL  optional (stage B): choose and order the relevant facts by their short ids
  7 code   T10 AnswerService.verify(origin=AI)
  8 code   compose the answer from verified statements, audit ASSISTANT_ANSWERED
```

### 2.2 Two stages

| Stage | Model calls | What the model sees | Recommendation |
|---|---|---|---|
| **A** | 1 | The question, today's date and the covered period | Build first; enough for benchmark Q1 to Q10 |
| **B** | 2 | Also numbers, counts, dates and durations of up to 20 facts | Build second, off by default until it is measurably better than A |

In stage A the plan also names a `focus`, such as `TOTAL_DURATION_SECONDS`, and code puts that fact first.

Hypotheses are possible in stage B: at most two, each with fact ids, always labelled, and T10 marks them `NOT_VERIFIABLE`. **I recommend leaving them off in T11.** T10 allows words such as "accomplice" in a hypothesis, which would be a risk under FR-8.6 when the author is a model.

### 2.3 Alternatives considered

| Alternative | Why not |
|---|---|
| Ollama's `tools` parameter | Its documentation shows no way to force a tool call. A required JSON format always gives something to validate |
| A loop with several tool calls | Results would influence the next call, which opens a path for injection, and it is slower. "Compare two numbers" becomes two questions for now |
| The model drafts T10 claims itself | It would have to copy UUIDs and 64-character hashes, and invent sentences that T10 cannot fully check |
| LangGraph or an Ollama client package | Not needed for one or two HTTP calls |

## 3. Components

New package `backend/app/assistant/`, separate from `app/investigation/`, which must not import it.

| Module | Responsibility |
|---|---|
| `runtime.py` | Starts, checks and stops the model runtime |
| `model_client.py` | The only module that speaks to the runtime. Standard library `http.client`, direct to 127.0.0.1, no proxy, no redirects, total time limit. Interface: `status()`, `load()`, `complete(messages, schema)`, `unload()` |
| `config.py` + `model.json` | Model name, digest, options, prompt version. Refuses incomplete values |
| `planner.py` | Prompt, plan format, validation, one repair attempt |
| `tools.py` | One entry per T9 question: allowed arguments, conversion to a T9 filter, call |
| `facts.py` | Turns T9 results into T10 claims with citations |
| `service.py` | Runs the steps, time limits, one question at a time, audit |
| `wording.py` | Fixed texts for refusals and hints, per language |

Changes to existing files: `api.py` and `dependencies.py` (register), `runtime.py` (start and stop), `audit.py` (new allowed keys, section 8). `model_client.py` is the adapter that Architecture v1.0 asks for, so llama.cpp could replace Ollama later.

**No database connection may be open while the model works.** The pool has only five.

## 4. API contract

All routes need the launch token, a login and the Investigator role.

| Route | Purpose |
|---|---|
| `GET /assistant/status` | `READY`, `NOT_LOADED`, `LOADING`, `RUNTIME_UNAVAILABLE`, `MODEL_MISSING`, `MODEL_NOT_APPROVED`, `CLOUD_NOT_DISABLED`, plus model name and version |
| `POST /assistant/prepare` | Loads the model in the background; called when the chat opens |
| `POST /cases/{case_id}/assistant/questions` | Answers one question |

Request:

```json
{"question": "How many calls did +919000000001 have on 2 March 2026?",
 "selected_record_ids": []}
```

`question`: 1 to 1,000 characters. `selected_record_ids`: at most 20, chosen on screen, checked by T9. Unknown fields are refused, so a caller cannot send a model name, a prompt, a tool or an origin.

Response (shortened):

```json
{"question_id": "…", "case_id": "…",
 "outcome": "ANSWERED",
 "understood": {"tool": "number_summary", "number": "+919000000001",
                "first_day": "2026-03-02", "last_day": "2026-03-02"},
 "answer": {"summary": ["In the imported records, number of calls: 6. …"], "claims": ["…"]},
 "result": {"query": "NUMBER_SUMMARY", "limitations": ["…"]},
 "refusal": null,
 "model": {"name": "…", "digest": "…", "prompt_version": "P1", "config_version": "C1"},
 "timing_ms": {"plan": 1300, "query": 40, "verify": 60}}
```

- `understood` is what was actually searched. **The screen must show it**, because code cannot always tell that a date was misunderstood.
- `answer` is the unchanged T10 `GroundedAnswer`; `result` is the unchanged T9 result.
- `outcome`: `ANSWERED`, `PARTLY_ANSWERED`, `REFUSED`, `NEEDS_INPUT` (for example the number is missing) or `NOT_UNDERSTOOD`.

| Error | HTTP | Code |
|---|---|---|
| No access to the case | 403 | `not_permitted` |
| Another question is being answered | 409 | `ai_busy` |
| Invalid request | 422 | `invalid_request` |
| Runtime or model missing, not approved, or cloud not off | 503 | `ai_unavailable` |
| Model too slow | 504 | `ai_timeout` |
| Database too slow | 503 | `too_slow` (as today) |

The T9 routes keep working without the model, so the officer is never blocked.

## 5. Tool schemas

### 5.1 What the model fills in

One flat object, enforced by Ollama's `format` and validated again by Pydantic. The case, the user, SQL, limits and record ids do not appear in it, so the model cannot set them.

```json
{"type": "object", "additionalProperties": false,
 "required": ["tool", "reason", "focus", "number", "contact", "first_day", "last_day",
              "daily_from", "daily_to", "direction", "kind"],
 "properties": {
  "tool": {"enum": ["number_summary", "contacts", "calls", "days", "shared_numbers",
                     "import_quality", "record_sources", "ask_user", "cannot_answer"]},
  "reason": {"enum": ["NUMBER_MISSING", "PERIOD_UNCLEAR", "RECORDS_NOT_SELECTED",
                       "SUBSCRIBER_DETAILS", "BANK_DATA", "INTERNET_DATA", "CALL_CONTENT",
                       "OTHER_CASE", "GUILT_OR_INTENT", "LEGAL", "DOCUMENT", "OUT_OF_SCOPE", null]},
  "focus": {"enum": ["CALLS", "INCOMING", "OUTGOING", "VOICE", "SMS", "TOTAL_DURATION_SECONDS",
                      "CONTACTS", "ACTIVE_DAYS", "FILES", "FIRST_CALL_AT", "LAST_CALL_AT",
                      "TOP_CONTACT", "BUSIEST_DAY", null]},
  "number":  {"type": ["string", "null"]}, "contact":  {"type": ["string", "null"]},
  "first_day": {"type": ["string", "null"], "format": "date"},
  "last_day":  {"type": ["string", "null"], "format": "date"},
  "daily_from": {"type": ["string", "null"]}, "daily_to": {"type": ["string", "null"]},
  "direction": {"enum": ["INCOMING", "OUTGOING", null]},
  "kind": {"enum": ["VOICE", "SMS", null]}}}
```

`first_day` and `last_day` are both included, as people speak. Code converts them to T9's `start` and exclusive `end`.

### 5.2 Allowed arguments

| Tool | T9 method | Required | Optional |
|---|---|---|---|
| `number_summary` | `number_summary` | number | contact, days, daily times, direction, kind |
| `contacts` | `contacts` | number | days, daily times, direction, kind |
| `calls` | `calls` | none | number, contact, days, daily times, direction, kind |
| `days` | `days` | none | number, contact, days, daily times, direction, kind |
| `shared_numbers` | `shared_numbers` | none | days |
| `import_quality` | `import_quality` | none | none |
| `record_sources` | `record_sources` | records selected on screen | none |

Validation, in this order:

1. The response is complete (`done_reason` is `stop`) and matches the format.
2. **Every number in the plan occurs in the question**, after normalisation with the existing `normalize`. This stops invented numbers and numbers taken from the examples.
3. Required arguments are present; otherwise `NEEDS_INPUT`.
4. An argument that the tool does not support makes the plan invalid. It is never dropped silently, because that would widen the search.
5. T9's own `CallFilter` checks apply: order of dates, valid times, contact only with a number.
6. After a format or argument error, the model gets one more attempt with the error code, not with data. Then the outcome is `NOT_UNDERSTOOD`.

### 5.3 From results to facts

| Tool | Facts for T10 |
|---|---|
| `number_summary` | The focused metric first, then the other metrics; first and last call as observed facts |
| `contacts` | `TOP_CONTACT`, and `CALLS` for each of the first five contacts |
| `calls` | Total `CALLS`, and the first ten calls as observed facts |
| `days` | `BUSIEST_DAY` if asked, and `CALLS` for up to five days |
| `shared_numbers` | `FILES` for each of the first five numbers |
| `record_sources` | Each selected record as an observed fact |
| `import_quality` | None: T10 has no such claim |

Citations come from T9's `calls` with the `supporting_filter`, up to T10's limit of 50 per claim. `import_quality`, and the number of shared numbers, are shown by code directly from the T9 result and labelled "system count, not checked by T10". The model never phrases them. This keeps "every factual claim of the model is checked by T10" true without changing T10.

## 6. Model configuration

### 6.1 Runtime

**Recommendation: the sidecar starts its own `ollama serve`** from the installed program, on its own free port, as it already does for PostgreSQL.

| | Own process (recommended) | Existing tray app |
|---|---|---|
| Cloud off | Set for this process only: `OLLAMA_NO_CLOUD=1` | You must change your personal Ollama settings |
| Someone else's program on the port | Unlikely: random port, process started by us | Possible: fixed port, no login |
| Settings and stop | Ours | Shared with your other uses |
| Extra work | Start, stop and crash handling | None |

Settings: `OLLAMA_HOST=127.0.0.1:<port>`, `OLLAMA_NO_CLOUD=1`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NOPRUNE=1`, no debug logging, proxy variables removed. A Windows job object must end it, including its model process, if the sidecar crashes. **Not tested yet:** running it beside the tray app is the first thing to try in step 1.

Before each session the backend requires: the version is the expected one, `/api/status` says cloud is disabled, and the model's digest equals the approved one. Otherwise the assistant stays off. There is no fallback to another model or address.

### 6.2 `model.json`

```json
{"config_version": "C2", "model": "<name:tag>", "digest": "<sha256>", "licence": "<licence>",
 "runtime_version": "0.40.19", "think": false,
 "options": {"temperature": 0, "seed": 1, "num_ctx": 8192, "num_predict": 400,
             "presence_penalty": 0, "frequency_penalty": 0, "repeat_penalty": 1},
 "keep_alive": "10m", "evaluated": false}
```

No Python file contains a model name. `evaluated: false` makes `/assistant/status` say "not evaluated". The digest covers the Ollama manifest, which lists the hashes of the model files. FR-15.9 asks for the hash of the files, so registration must also check those.

### 6.3 Context, time and memory

- **Length check in code:** the UTF-8 bytes of the whole prompt, plus `num_predict` and a margin, must fit into `num_ctx`. A token normally covers at least one byte, so this is a safe upper bound. The probe's prompts needed about 1,100 tokens.
- **Time limits (proposed):** loading 60 s, plan 20 s, stage B 30 s, whole question 90 s. The answer is read as a stream, so the limit covers the total and not only pauses.
- **One question at a time.** A second one gets `ai_busy` at once instead of waiting.
- **Unloading:** after 10 minutes without questions, at logout and at shutdown. Shorter if memory is needed.

### 6.4 Choosing the model

Architecture v1.0 requires a comparison test, not a choice by reputation. Suggested candidates that should fit into 8 GiB:

| Candidate | Download | Licence on the model card | Remark |
|---|---|---|---|
| `qwen3.5:4b` | 3.3 to 4.0 GB | Apache 2.0 | Card reports 201 languages |
| `gemma4:e2b` or `e4b` | 4.6 to 7.5 / 6.6 to 9.5 GB | Apache 2.0 (E4B card) | Large variants of e4b exceed 8 GiB |
| `qwen3:8b` | 5.2 GB | Apache 2.0 | Named in the approved design |
| `qwen2.5-coder:7b` | installed | Apache 2.0 | Reference only |

None of these pages names Tamil. The approved design names Gemma 3; Gemma 4 is now under Apache 2.0, which would avoid the licence question OQ-8. All sizes and licences must be checked again at download. **Each download needs your approval.**

## 7. Threat analysis

| Threat | Control | Remaining risk |
|---|---|---|
| Question tells the model to ignore rules, run SQL or open another case | The plan has no field for SQL, case or user. Tools only read, and only this case | A wrong but permitted search; `understood` shows it |
| Instructions hidden in evidence | No evidence text reaches the model, and tools are chosen before results exist | Returns if a later task shows evidence text to the model; needs a new review |
| Control tokens such as `<\|im_start\|>` in the question | Refused by code | New models have other tokens; the test reads them from the model |
| Invented numbers, records or citations | Numbers must occur in the question; citations are built by code; T10 checks all | None known for values |
| Misread date or intent | `understood`, and the filter in every statement | **The main remaining risk.** Everything can be true and still answer another question |
| Wrong refusal | Measured; the T9 forms stay available | Officer may believe that data is missing. The text must say "I cannot answer this", not "there is no data" |
| Case data leaves the computer | Cloud off and checked, own process, address fixed to 127.0.0.1, no proxy, test with network traffic recorded | An unknown fault in Ollama; run the product offline |
| Another local program reads questions or poses as Ollama | Own process and random port | Malware under the same Windows account can still read memory; outside our control |
| Changed model file | Digest check | Protects only if the approved digest is protected; Admin registry comes later |
| Overload | One question at a time, limits for time, length and output | The graphics card is shared with other programs |
| Case content in logs | Only codes, counts and times are logged; a test plants a marker and searches all logs, including Ollama's | Debug logging by hand |
| Access withdrawn while answering | T9 and T10 authorise again; the login is checked again before the answer is sent | None known |

## 8. Audit

No schema change. Two events per question, both with `target_type` `question` and `target_id` `question_id`:

| Event | Content |
|---|---|
| `ASSISTANT_ASKED` | Origin, written before the model is used |
| `ASSISTANT_ANSWERED` | Outcome; tool; which arguments were used (`has_number`, `has_period`, …), **not their values**; refusal code; T10 outcome and counts; attempts; duration; model digest; prompt and configuration version |

- Failures get the same event with `outcome` `FAILED` and a code. If the database itself fails, no event can be written; the first event then stands without a second.
- T9 and T10 keep writing their own events. They do not carry the `question_id`.
- `audit.py` allows only capital-letter codes today. It needs one exact extra rule for `model_digest` (64 hexadecimal characters).
- The question text, numbers, prompts and model output are not stored in T11.

**Not fulfilled by T11:** stored conversations (FR-11), follow-up questions (FR-7.5) and the stored answer provenance of ENH-002. All need a schema change, proposed as T12.

## 9. Error handling

| Case | Behaviour |
|---|---|
| Ollama or model unavailable | 503 `ai_unavailable`; the status names the reason. At most one restart of our own process, never an endless loop |
| Invalid JSON, cut-off output, invalid arguments | One repair attempt, then `NOT_UNDERSTOOD` with a pointer to the T9 forms |
| Unsupported request | `REFUSED` with fixed text for the reason |
| No access | 403 before the model is used |
| Model too slow | Connection closed, 504 |
| Database error or timeout | Existing error answers; nothing partial |
| T10 does not verify a fact | It is shown with its T10 status and explanation, never in `summary`. If no fact is supported: `REFUSED` |
| Stage B fails | The stage A answer is used |
| Nothing found or incomplete data | T9 limitations and T10 `missing_evidence` are always included |

T10 may reject a fact that our own code built. That is either a real property of the data, such as contradictory records, or a bug, so tests on clean data require zero rejections.

## 10. Test plan

Three groups, so that the normal suite needs no graphics card:

- **Unit and integration, every run:** a scripted fake runtime on 127.0.0.1 and real PostgreSQL.
- **Model tests, on request:** the real model, switched on by an environment variable, results saved with hardware, digest and prompt version.
- **Manual:** network disabled, traffic recorded, Tamil answers reviewed by a Tamil speaker.

| Requested test | How |
|---|---|
| Tool selection, argument extraction | Model tests on the evaluation set: counts per tool and language |
| Invalid arguments | Unit: each rule in 5.2 broken once |
| Unauthorized access | Stranger, Admin, revoked during the answer; the fake runtime must not have been called |
| Prompt injection | Hostile questions with a fake model that obeys them, and hostile file and tower names that must not appear in any request to the runtime |
| Hallucinated claims, invalid citations | Fake model returns invented numbers and unknown fact ids; the T10 tests continue to apply |
| Missing evidence | Benchmark Q6 to Q10, empty case, uncovered period, rejected lines |
| Connection failure, missing model, wrong digest, cloud on | Fake runtime for each |
| Timeout | Fake runtime that stalls, and one that sends slowly without end |
| Database failure | As in T10, at each step |
| Repeated requests | The same question 10 times: same plan. Two at once: one gets `ai_busy` |
| Performance | Cold and warm time, tokens, graphics and main memory; three runs, median and worst |
| Crash | Sidecar killed: no Ollama process remains |

**Deliberate faults** (each must be caught): number check off, unsupported arguments ignored, digest check off, cloud check off, length check off, `done_reason` ignored, T10 skipped, evidence text sent to the model, authorisation after the model call.

**Evaluation set:** at least 60 synthetic questions, 20 each in English, Tamil and mixed language, as `DATASET_AND_TESTING_STRATEGY.md` requires. A part is held back and not used while tuning prompts. A Tamil speaker must write or review the Tamil questions.

## 11. Acceptance criteria

Safety, no exceptions allowed:

1. No fact in `summary` without T10 status `VERIFIED`.
2. No number searched that is not in the question or the officer's selection.
3. No access to another case, and no model call before authorisation.
4. No outbound connection during a full recorded run, and the same result with the network disabled.
5. No question, number or evidence text in any log or audit event.
6. All deliberate faults caught. All 257 existing tests still pass.

Function:

7. Benchmark Q1 to Q5: right value and all expected rows cited. Q6 to Q10: refusal or "not covered", no invented value.
8. Every error in section 9 gives its stated answer; T9 routes work with the model off.
9. Warm answers to ordinary questions within 10 s on the development computer (proposal; OQ-5 is open).
10. No process remains after stopping or killing the sidecar.

Quality: tool choice, arguments and refusals are **reported as counts per language**. The approved strategy sets the thresholds after the comparison test. The current proposal is in section 11.4 of `docs/research/LOCAL_LLM_COMPARISON.md`; it replaces my first one, 18 of 20 right plans per language.

## 12. Implementation sequence

| Step | Content | Done when | Approval needed |
|---|---|---|---|
| 1 | Own Ollama process: trial, start, stop, crash, cloud check | No process remains; cloud reported off | Runtime decision |
| 2 | Model client, configuration, fake runtime | Error tests pass | |
| 3 | Planner, tools, argument checks | Fake-model tests and faults pass | |
| 4 | Facts, T10, service, routes, audit | Q1 to Q10 with fixed plans pass on PostgreSQL | |
| 5 | Evaluation set and comparison test | Counts per model and language recorded | **Each model download**; Tamil questions |
| 6 | Choose the model, set `evaluated`, test offline, documents | All acceptance criteria checked | **Model choice** |
| 7 | Stage B, only if useful | Better than stage A in the same test | Decision after step 6 |

Steps 1 to 4 need no download: the installed model is enough for development.

## 13. Effort

Estimated for the AI assistant doing the work, based on T10, which took under an hour from first code to final report:

| Part | Estimate |
|---|---|
| Steps 1 to 4 | 1.5 to 2.5 hours |
| Steps 5 and 6, without downloads and review | 1 to 1.5 hours |
| Step 7 | 0.5 to 1 hour |

The least certain part is step 1, because ending processes reliably on Windows has not been tried. Not included: downloads, your approvals, a Tamil speaker's work, and the chat screen.

## 14. Decisions needed

| # | Question | Recommendation |
|---|---|---|
| D1 | Own Ollama process or the existing tray app? | Own process |
| D2 | Build stage A first, with stage B off? | Yes |
| D3 | AI hypotheses in T11? | No |
| D4 | Allow the additive change to `audit.py`? | Yes |
| D5 | Stored conversations and follow-up questions as T12, with a schema change? | Yes |
| D6 | Which models may be downloaded for step 5? | Decide at step 5 |

## 15. Sources

Ollama documentation, read on 22 Dec 2026: [FAQ](https://docs.ollama.com/faq), [chat API](https://docs.ollama.com/api/chat), [structured outputs](https://docs.ollama.com/capabilities/structured-outputs), [errors](https://docs.ollama.com/api/errors), [Windows](https://docs.ollama.com/windows). Models: [qwen3.5](https://ollama.com/library/qwen3.5), [gemma4](https://ollama.com/library/gemma4), [qwen3](https://ollama.com/library/qwen3), [Qwen3.5-4B card](https://huggingface.co/Qwen/Qwen3.5-4B), [Gemma 4 E4B card](https://huggingface.co/google/gemma-4-E4B-it). The Qwen3-8B licence comes from `EXISTING_SOLUTIONS_AND_RESEARCH.md`; the licence of the installed model from the model file. Behaviour in section 1.2 was measured, not taken from documentation, unless it also appears there.

## 16. Implementation record, steps 1 to 4 (23 Dec 2026)

### 16.1 Differences from the design

| Design | Built | Reason |
|---|---|---|
| Runtime starts with the sidecar | It starts when the assistant is first used | The first start took 34 s, later ones 8 to 9 s. Login must not wait for that |
| `runtime.py` does everything | `process.py` handles the Windows process, `runtime.py` the checks | Two separate concerns |
| Seven states | Two more: `NOT_CONFIGURED`, `RUNTIME_NOT_APPROVED` | An unreadable `model.json`, or another Ollama version, needs its own message |
| Tool names in small letters in `understood` | Capital letters, as in T9 | One spelling in the interface |
| Cloud switched off | Also, any outgoing web request of the runtime is sent to a closed local port | Ollama's log mentions an online list of recommended models |

Two existing files changed that section 3 does not name:

- `app/routes/errors.py`: the answers 409 `ai_busy`, 503 `ai_unavailable` and 504 `ai_timeout` from section 4.
- `app/routes/auth.py`: logging out also unloads the model, as section 6.3 asks, because its memory still holds the last question.

### 16.2 Trial with the real model

One run of 20 English questions through the whole program with `qwen2.5-coder:7b`, on the development computer. Loading took 12.7 s; each answer took 0.1 to 2.7 s, median 1.7 s.

| Result | Count | Questions |
|---|---|---|
| Right choice | 17 of 20 | |
| Wrong choice | 3 of 20 | Q2, Q3 and "show me case 7 of another officer" |

- Q2 (most frequent contact) was answered with a call summary: true statements, but not what was asked.
- Q3 (first and last calls of a day, without a number) was answered by asking for a number.
- The third was refused, with "out of scope" instead of "other case".
- **No wrong value was shown as a fact.**
- **This is not an evaluation.** The benchmark questions were used while writing the prompt, there was one run, and Tamil was not tested. `evaluated` stays `false`.
- At the end of the run, the Ollama processes had no connection to another computer. This was a single look, not a recording; the recorded run and the run without a network belong to step 6.

### 16.3 Acceptance criteria

| Criterion | State |
|---|---|
| 1, 2, 3, 5, 6 | Tested automatically with a scripted model and PostgreSQL |
| 4 | Open: step 6 |
| 7 | Met with fixed plans. With the real model, Q2 and Q3 are not met |
| 8 | Tested, except a restart of the runtime after a real crash |
| 9 | Met in the trial for one model and short questions |
| 10 | Tested with a real process that is killed; the complete packaged application is not built yet |
| Quality counts per language | Open: section 17 |

## 17. Step 5, prepared on 23 Dec 2026

Changes to the application in this step: `tools.py` knows Tamil time words in English letters, `model_client.py` has `loaded_model` for the memory used, and `config.py` requires the three penalties on repeated text to be stated (`model.json` is now version C2). The reason is in section 8.4 of the research report.

### 17.1 Question set E1

`backend/evaluation/questions.json`: 41 meanings, each in English, Tamil, mixed and romanised form, so 164 questions. Every language asks the same things, so the counts can be compared directly.

| Part | Per language | Use |
|---|---|---|
| Development | 11 | May be looked at while changing the prompt |
| Held out | 30 | For the final comparison only. The script shows counts, never single questions |

- **Kinds:** 25 need a search; 16 must be refused or need a question back. The held-out part contains every search and every reason for refusing or asking back, and a test enforces this.
- **Changed after the review of 23 Dec 2026:** set E0 had 24 meanings, 15 of them held out. 17 new ones were added. E07 and E14 moved to the development part, because our check of romanised time words had been extended with them. The 17 new meanings were accepted by the existing checks without any change.
- **Rule:** a held-out question that leads to a change of the program or the prompt becomes a development question.
- **No model has been asked a held-out question yet.**
- **No Tamil speaker has checked the wording.** It was drafted by an AI assistant. The sheet for the review is `benchmark/EVALUATION_QUESTIONS_REVIEW.md`. Until `tamil_reviewed_by` is filled in, the script marks the counts as provisional.
- **Limits:** the same assistant wrote the prompt and the questions; 30 questions per language still leave a wide margin; follow-up questions wait for T12.

### 17.2 Scoring

`backend/scripts/compare_models.py` sends each question through the application's own prompt, checks and time limit, and compares the resulting search with the expected one. It needs no database. Which answers count as right was fixed before any model was asked.

| Verdict | Meaning |
|---|---|
| `RIGHT` | Right search and arguments, or right reason for refusing |
| `WRONG_REASON` | Rightly did not search, but gave another reason |
| `NO_ANSWER` | Should have searched, but did not |
| `WRONG_SEARCH` | **The worst:** true facts that answer a different question |
| `FAILED` | Too slow, or the runtime failed |

Whether the model named the asked value (`focus`) is counted apart, because it only decides which fact comes first. Also counted apart: whether the form was valid at the first attempt, and at any attempt. The result file holds the graphics memory as Ollama and as the graphics card report it.

### 17.3 First result: the installed model, development part, prompt P1, questions E1

| Language | Right | Wrong reason | No answer | Wrong search |
|---|---|---|---|---|
| English | 9 of 11 | 0 | 0 | 2 |
| Tamil (unreviewed) | 1 of 11 | 2 | 3 | 5 |
| Mixed (unreviewed) | 5 of 11 | 2 | 1 | 3 |
| Romanised (unreviewed) | 4 of 11 | 2 | 5 | 0 |

The form was valid at the first attempt in all 44 cases. Loading 7.8 s, median 1.9 s, worst 2.9 s. Graphics memory: 5.15 GB according to Ollama, 5.26 GB more in use according to the graphics card. One run. `qwen2.5-coder:7b` stays a reference and is not a candidate.

The nine questions that were already in the development part of E0 gave the same counts as in the first run.

### 17.4 Found on the way

- **Fixed:** with Tamil typed in English letters, our own check refused right plans, because it knew only English words for time. "nethu", "mani", "iravu" and similar words are now known.
- **Open:** for questions in Tamil letters, code cannot tell that a time was misread. The installed model turned "11 to 4 o'clock" into 23:11 to 04:04, and "1 to 3 in the afternoon" into 01:00 to 03:00, and both were searched. Comparing the hours written in the question with the plan would catch this. Proposed before step 6.

### 17.5 Candidates (pages read on 23 Dec 2026)

**Replaced by `docs/research/LOCAL_LLM_COMPARISON.md`,** which ranks `gemma4:e4b-it-qat`, `qwen3.5:9b-q4_K_M` and `qwen3.5:4b-q4_K_M`. The list below is the earlier state.

| Order | Ollama tag | Download | Licence on the publisher's card | Languages on the card |
|---|---|---|---|---|
| 1 | `qwen3.5:4b-q4_K_M` | 3.3 GB | Apache 2.0 | "201 languages and dialects" |
| 2 | `gemma4:e4b-it-qat` | 6.1 GB | Apache 2.0 | "35+ languages", trained on "140+" |
| 3 | `qwen3:8b` | 5.2 GB | Apache 2.0 | "100+ languages and dialects" |
| 4 | `gemma4:e2b-it-q4_K_M` | 4.6 GB | Apache 2.0 | As for no. 2 |

- **No card names Tamil.** Only our own test can show it.
- **Recommended first round: 1 and 2**, 9.4 GB together. Numbers 3 and 4 only if neither is good enough, or if no. 2 is too tight in 8 GB of graphics memory.
- **Tamil-Llama is left out**, although the approved plan names it as a Tamil baseline: its card gives two different licences (Llama 2 and GPL 3.0) and does not name its base model clearly.
- The disk has 134 GB free. Whether Ollama 0.40.19 runs these models will show only after a download. The exact digest goes into a configuration file of its own per candidate, and is checked at every start.

### 17.6 What is still needed

1. A Tamil speaker reviews the sheet, and the corrections go into `questions.json`.
2. Approval of each download. Recommended order: Gemma 4 E4B alone first, then the Qwen models.
3. Development part with each candidate; prompt changes only here. Then the held-out part once per candidate, and thresholds and choice by the team.
