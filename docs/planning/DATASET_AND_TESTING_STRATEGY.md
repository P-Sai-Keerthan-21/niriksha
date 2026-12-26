# DATASET_AND_TESTING_STRATEGY

All test data is synthetic or lawfully obtained and authorised (FR-15.7). We have **no real operator or bank samples**; every layout below is an invented but plausible layout until real ones are provided (OQ-4). Numeric targets are our own proposals, not from the PDF.

## 1. Synthetic data generator (we build it)

A seeded Python generator (same seed = same output) produces cases with **ground-truth manifests** listing planted facts, so tests compare outputs to known answers.

| Artifact | Variants to generate |
|---|---|
| CDR | CSV and XLSX/XLS; with and without metadata lines above the header; 3-4 invented operator layouts with different column names/orders/date formats; 1k, 100k, 1M rows |
| IPDR | 2-3 layouts; IPv4 and IPv6; NAT/public IP present or absent |
| CAF | CSV and text-layer PDF; Tamil and English fields; missing fields |
| Bank statements | CSV, XLSX, PDF; 3-4 invented bank layouts; UPI narrations; balance-continuity |
| Cases | 10+ cases for one IO with planted shared entities (same phone in different formats, IMEI, account, IP); a second IO with decoy overlaps |
| Planted patterns | call forwarding, night calls, spikes, call then bank transaction within N minutes, credit-then-debit, round amounts |
| Bad data | invalid dates, bad phone numbers, truncated rows, duplicate rows, wrong encodings, empty and corrupt files, password-protected files, mis-named extensions |
| Tamil content | Tamil names, addresses, narrations; Tamil, English and mixed questions with expected answers |
| Injection | records containing instruction-like text ("ignore previous rules...") |

Each ground-truth manifest records: expected counts, rankings, matches, links, and which questions are answerable or not.

## 2. Test pyramid

| Level | Tooling | Scope |
|---|---|---|
| Unit | pytest, Vitest | normalisers, parsers, hashing, rule engine, verifier, placeholder scanner |
| Integration | pytest with a real PostgreSQL | import -> DB -> analysis queries; audit coverage; role matrix |
| End-to-end | Playwright (Electron support to verify) | the 10-step prototype workflow |
| AI evaluation | custom harness | accuracy, language, refusal, fabrication, citation validity |
| Security | scripted tests | see SECURITY_AND_PRIVACY_PLAN |
| Performance | scripted benchmarks | see below |

## 3. Parser testing

- Table-driven tests: one fixture per layout; assert exact parsed field values for sampled rows and exact totals.
- Invariant: rows read = accepted + rejected, always (FR-5.6).
- Every parsed row resolves back to the source cell/page (FR-5.5): sample 1,000 random rows and check.
- Fuzz-style tests: random corruption of fixtures must produce rejects with reasons, never a crash or silent loss.
- Classification accuracy (FR-3.4) on the labelled set; target: all fixture layouts correct, with a documented list of failures.

## 4. Metrics and procedures

| Area | Metric | Procedure | Proposed target |
|---|---|---|---|
| Evidence integrity | files unchanged | hash + mtime snapshot of evidence folder before/after every workflow step | 100% |
| Parser accuracy | field-level match to ground truth | compare parsed rows to manifest | >= 99% on our fixtures, failures listed |
| Reject handling | silent losses | read vs accepted+rejected | 0 |
| Cross-case links | recall and precision | planted links vs reported | recall 100%, zero cross-owner leakage |
| Analysis correctness | exact match | tool outputs vs manifest | 100% |
| Pattern detection | recall / false positives | planted vs clean data | recall target set after first run; report false positives |
| AI answer accuracy | answer correct vs known records | question set with expected answers | to be set after bake-off; report honestly |
| Citation validity | citations resolve and contain the stated fact | automated check | 100% for accepted answers |
| Numeric fidelity | numbers in answer appear in tool output | automated | 100% |
| Refusal correctness | refuses when data absent | unanswerable question set | report rate; fabricated numbers/names/dates target 0 |
| Language | correct reply language; Tamil/English/mixed answer quality | per-language sets scored by two team members (Tamil speakers) | report per language |
| Unprompted legal text | count | neutral prompts | 0 |
| Offline | works with network disabled | full workflow, network off | pass |
| Outbound traffic | connections made | firewall/packet capture during workflow | 0 |
| Performance | CDR 100k parse time; structured query latency | 3 runs, report median and worst on reference hardware | parse <= 120 s; query <= 3 s excl. LLM (our proposal; OQ-5) |
| Resumability | duplicate or missing rows after kill/restart | kill mid-job | 0 |

## 5. Tamil and mixed-language evaluation set

At least 60 questions (20 per language class) over the synthetic cases, written and checked by Tamil-speaking team members, covering profiles, rankings, windows, follow-ups, "what next?", document requests, legal-on-request, and unanswerable questions. Two scorers per answer; disagreements resolved and recorded.

## 6. Performance testing

Benchmarks at 10k, 100k, 1M CDR rows; bank PDF with many pages; concurrent chat while a parse job runs. Record hardware (CPU, RAM, GPU) with every result.

## 7. Requirement-ID coverage check

A small script (we will keep it in the repo) compares IDs in REQUIREMENT_TRACEABILITY_MATRIX.md with a list of test files tagged with the same IDs, and fails if a Mandatory ID has no test. It must be shown to fail when a test tag is removed.

## 8. Not tested yet
Everything. No code exists, no test has been run. This document is a plan.

## 9. Enhancement addendum 2026-12-22 (approved with Architecture v1.0)

All data stays synthetic or lawfully obtained (FR-15.7). Results are reported only after measurement on our own data; nothing below is a result.

| Test | Metric | Failure control | ENH |
|---|---|---|---|
| Citation quality | Citation precision, citation recall, fabricated-statement rate, correct refusal rate on questions whose answer is absent | Inject a wrong citation id and a wrong number: verifier must reject both | ENH-001 |
| Verifier mutation | Share of deliberate verifier breakages caught by tests | Disable the case-scope check: a cross-case test must fail | ENH-001 |
| Bilingual evaluation | Per language (Tamil, English, mixed, romanised): tool selection, argument accuracy, answer language, refusal | Question set includes planted absent-data items | ENH-003 |
| Entity resolution | Precision/recall on planted links; false-merge rate for look-alike numbers | Plant +91 versus 0-prefixed duplicates | ENH-004 |
| Timeline | Event count equals source rows; IST/UTC ordering | Planted midnight-boundary events | ENH-005 |
| Indicators | Per-rule precision/recall on planted data; threshold sensitivity; reported as synthetic-data results only | Planted negatives near thresholds | ENH-006 |
| Provenance | Every answer and document has file hashes, tool-call audit ids, model id, verifier result | Remove one field: the integration test must fail | ENH-002 |
| Run record | One `analysis_run` per deterministic tool call; UPDATE/DELETE rejected | UPDATE as the application role must fail | ENH-007 |
| Replay (Future scope) | Unchanged data replays equal | Altered input must mismatch | ENH-010 |
