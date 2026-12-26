# AGENTIC_AI_DESIGN

Principle: **the model understands language and decides which tools to call; deterministic code retrieves records and computes numbers; a verifier checks every claim before the officer sees it.** This is how we meet FR-7.3, 7.4, 15.4 and 15.5.

## 1. Single agent, not many

The PDF lists tasks, not agents. The seven "specialist agents" (retrieval, CDR, IPDR, financial, correlation, guidance, document generation) are better as **tools** than as separate LLM agents: each is a deterministic function with a clear input and output. One orchestrator model chooses tools. Reasons: fewer failure points, one prompt to test, easier citation tracking, lower memory use on a local machine. We would add a second model call only where a task is purely linguistic (e.g. conversation summarising).

## 2. Where the model is useful, and where it must not be used

| Task | Who does it | Why |
|---|---|---|
| Understand Tamil/English/mixed question, pick tool and arguments | Model | Language understanding |
| Count, sum, rank, date arithmetic, windows, joins | Deterministic code (SQL/Python) | Exactness; FR-15.4 allows code |
| Pattern detection (forwarding, night, spikes, credit-then-debit, round amounts) | Deterministic rules with configurable thresholds | Reproducible, explainable |
| Cross-case matching | Deterministic (normalised entity index) | Must cite case and row |
| Explain results in the officer's language | Model | Fluency |
| Next-step suggestions | Detectors find gaps/leads; model ranks and phrases | Each step must cite its finding (FR-9.2) |
| Legal suggestions | Lookup in curated legal table; model matches facts to provisions on request only | Model memory is unreliable for statute text |
| Document drafting | Template engine fills fields from the database; model only helps compose optional prose | No placeholders left unfilled (FR-12.3) |
| Parsing files | Deterministic parsers | Never the model |

## 3. Tool catalogue (first version)

Each tool takes the active case id implicitly (not model-controlled) and returns rows with citation ids.

- `number_profile(number)` FR-8.1
- `top_contacts(number, n)`, `busiest_days(number)`, `calls_in_window(number, start, end)`, `first_last_calls_per_day(number)`, `unique_vs_repeat(number)` FR-8.2
- `match_calls_to_bank(window_minutes)`, `match_ip(ip)` FR-8.3
- `detect_forwarding()`, `detect_night_activity(from, to)`, `detect_spikes()` FR-8.4
- `detect_credit_then_debit(max_gap)`, `detect_round_amounts()` FR-8.5
- `find_common_entities(value)` FR-2.4
- `lookup_rows(citation_ids)` fetches records for explanation
- `list_evidence()`, `case_summary_data()` FR-9.3
- `suggest_gaps()` FR-9.1
- `legal_lookup(topic)` enabled only when the officer asked (FR-10.1)
- `prepare_document(kind, template_id)` returns missing mandatory fields or a generation preview (FR-12.x); generation needs the officer's confirmation

There is deliberately **no free-form SQL tool**: the model cannot write queries, so it cannot reach other cases or invent joins.

## 4. Answer protocol and verifier (the core of FR-7.3/7.4)

1. The model calls tools; tool results are the only facts it may use (FR-15.4).
2. The model returns structured output (JSON schema, supported by the local runtime, reference 8): a list of statements, each with `text`, `citation_ids`, and for numbers `value_refs` pointing to tool outputs.
3. **Verifier (code):**
   - every statement that asserts a fact must have at least one citation;
   - each citation must exist and belong to the active case or to the officer's linked cases;
   - every number, date, name and phone number in the text must appear in the cited tool output;
   - no legal text unless the legal tool ran on request;
   - findings use indicator wording, not guilt wording (FR-8.6).
4. On failure: retry once with the error fed back; then return a plain "I could not verify this from the data" message with the rows found. The officer never sees an unverified statement as fact.
5. If tools return nothing relevant: fixed refusal in the officer's language stating the data does not contain the answer (FR-7.4).
6. The rendered answer shows citations as clickable source references (case, file, row/page). OCR-based citations show "OCR extract" and confidence (FR-6.5, Tier C).

## 5. Language handling (FR-7.2, 15.3)

- Detect script and language of the question; instruct the model to answer in that language; mixed input -> reply in the dominant language.
- Normalise phone numbers (digits, +91 handling), dates (Tamil month names if used) and numerals before tool calls.
- Bilingual glossary for telecom, banking and legal terms (CDR, IPDR, CAF, IMEI, UPI, narration, etc.) injected into the system prompt and used in the evaluation set.
- Risk: small local models can be weak in Tamil. We test first (section 8) and fall back to: Tamil input understood -> tools -> answer templates in Tamil written by us for common results, with the model only paraphrasing.

## 6. Memory and context (FR-11)

- Store every message per case (FR-11.1). Each request builds context from: system prompt, last N turns, rolling summary of older turns (FR-11.2), and a small "conversation state" object (last number, time window, last tool results) to resolve follow-ups such as "and the same number last month?" (FR-7.5).
- Context never includes another case's chat (FR-11.3). Linked data from other cases enters only through `find_common_entities` results with citations.
- Summaries are generated by the model but are labelled as summaries and never treated as evidence; facts are always re-fetched from the database.

## 6a. Prompt-injection and untrusted evidence

Evidence text (bank narrations, CAF addresses, OCR output, file names) is **data, not instructions**. Controls: tool results are passed in clearly delimited data fields; the model has no side-effect tools (no file writes outside the output folder, no network, no email); document generation needs officer confirmation; the verifier rejects outputs not backed by tool results; a red-team test set includes records containing instruction-like text.

## 7. Guidance, legal, and documents

- FR-9: gap detectors (for example: frequent contact whose CDR is not in the case; CAF address not verified; recipient account without statement) produce candidate steps with `finding` and `citation_ids`; the model orders and words them.
- FR-10: the legal tool is callable only if the officer's message asks for it (intent check in code, not only in the prompt). Output is labelled advisory and subject to Legal Cell verification, and lists the case facts it relies on. Statute texts come from a curated, versioned local table (OQ-9).
- FR-12: the officer asks in chat; the system selects or asks for a template, fills fields from the database, asks for missing mandatory fields, then generates.

## 8. Model selection plan (FR-15.1, 15.2, 15.3, 15.11, 15.12)

Week 1 bake-off on our own harness. Candidates (see EXISTING_SOLUTIONS_AND_RESEARCH.md): Qwen3 (4B/8B; Apache 2.0 per the model card), Gemma 3 (4B/12B; Gemma Terms of Use, OQ-8), plus Tamil-Llama as a Tamil-specific baseline. Sarvam-1 is a completion model under a non-commercial licence and looks unsuitable (reasoning from the model card). Others may be added after a wider search.

Measures per candidate: tool-calling success rate; structured-output validity; Tamil/English/mixed answer correctness; refusal correctness; fabricated-statement rate; latency and memory on our reference machine. Choose the smallest model that clears the thresholds in DATASET_AND_TESTING_STRATEGY. Record base model, version, licence and our added prompts/rules/tools in the model card (FR-15.2, 15.10) and register file hashes (FR-15.9).

## 9. Reproducibility and audit

Temperature low (0 where possible); the exact model name/version/hash and prompt-template version are stored with each chat session and each generated document (FR-15.9). Each answer stores its tool trace for audit and for the evaluation harness.

## 10. Known failure modes to test

Wrong tool arguments (number formats); the model answers from its own knowledge; invented sources; mixing cases; Tamil morphology breaking entity extraction; over-long context; model refuses valid questions; verifier too strict (false rejections). Each has a test in the AI-eval suite.

## 11. Enhancement addendum 2026-12-22 (approved with Architecture v1.0)

Architecture decision: **keep the single agent plus deterministic tools; no free-form SQL tool.** Research reviewed (abstract level) does not support changing it; see RESEARCH_GAPS_VALIDATION.md.

Additions:
1. Verifier checks (ENH-001): cited ID exists; ID belongs to the active case or an authorised linked case; numbers, dates, names and phone numbers match tool output; no uncited factual statement; one repair attempt, then refusal text in the officer's language. The verifier checks references and values only, **not** whether the reasoning is sound. Say this in user documentation.
2. Data-insufficiency path: when tools return nothing relevant the answer is a fixed refusal, never a guess (FR-7.4). The agent may suggest which evidence the officer could obtain (FR-9.1) with source-linked reasons (FR-9.2).
3. Language layer (ENH-003): glossary and normalisers run in code before tool calls; tools take structured arguments so Tamil understanding is needed mainly for intent and argument extraction. Candidate models are compared in the bake-off on target hardware; other authors' benchmark numbers are not used as our evidence.
4. New tools (P1): `get_timeline(entity, window)`, `get_entity_profile(entity)`, `run_indicator(rule, params)`. Each returns rows with citation ids and writes an analysis_run (ENH-007).
5. P0 provenance (ENH-002): each answer stores source file hashes, audit-log ids of its tool calls, model id and verifier result; it does not need `analysis_run`.
6. Replay (ENH-010, Future scope) would cover deterministic tools only; LLM wording is not claimed to be reproducible.
