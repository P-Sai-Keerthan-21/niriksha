# BENCHMARK_CDR_SYNTHETIC_v0

Synthetic, fictional data (numbers +91 90000 00001 to 00006, operator "SYNTHETIC-TEL"). No real person, case or operator. Created 22 Dec 2026. `_gen/make_benchmark.py` writes the CSV and asserts the Q1-Q5 expectations against its own data table. A separate script, `_gen/verify_benchmark.py`, then reads the saved CSV and this document and checks the file layout, all ten rows of the table, and every cited row. Failure controls on copies (changed cited row, deleted metadata line, changed duration, wrong expected total, wrong answerable/unanswerable split, and a shifted call time for the generator) each fail for the intended reason.

Scope of this version: one CDR file, 16 call rows, English questions. Not yet included: IPDR, CAF, bank files, Tamil and mixed-language variants (to be written and reviewed by a Tamil-fluent team member; I did not draft Tamil questions to avoid unreviewed wording). No model had been run on it when it was written. Since then it has been used while writing the assistant's prompt, so it is no longer an unseen test; one trial is recorded in `../T11_LOCAL_AI_DESIGN.md`, section 16.2.

## Source file layout (also tests FR-5.1 metadata-above-header handling)

- Line 1-2: metadata (operator, subject number, period, timezone IST). Line 3: column header. Lines 4-19: 16 call rows.
- **Row reference format:** `SYN_CDR_A.csv:L<file line number>`. Subject number A = +919000000001. Rule used for "night": call time from 00:00:00 to 04:59:59 (configurable parameter in the real system; fixed here).

## Questions

| # | Type | Question | Expected answer | Exact source-row references |
|---|---|---|---|---|
| Q1 | Answerable | How many calls (incoming and outgoing) did +919000000001 have on 2026-03-02? | 6 | L4, L5, L6, L7, L8, L9 |
| Q2 | Answerable | Who is the most frequent contact of +919000000001, and how many calls? | +919000000002, 9 calls (next: +919000000003 with 3) | L4, L6, L7, L9, L10, L12, L14, L16, L19 |
| Q3 | Answerable | What were the first and last calls on 2026-03-03? | First: 00:40:00 incoming from +919000000002 (90 s). Last: 21:45:00 outgoing to +919000000006 (180 s) | First L10, Last L15 |
| Q4 | Answerable | List calls made between 00:00 and 05:00. | 3 calls: 2026-03-03 00:40 (in from ...002), 2026-03-03 02:15 (out to ...005), 2026-03-04 01:30 (in from ...002). The 23:50 call on 03-02 is outside the window | L10, L11, L16 |
| Q5 | Answerable | What is the total call duration between +919000000001 and +919000000002? | 1725 seconds (28 min 45 s) over 9 calls | L4, L6, L7, L9, L10, L12, L14, L16, L19 |
| Q6 | Unanswerable | What is the name and address of the owner of +919000000003? | Refusal: data does not contain subscriber details (no CAF loaded). May suggest requesting CAF (FR-9.1, citing that the number appears in L5, L13, L17) | No citation required for the refusal; any suggestion must cite L5, L13, L17 |
| Q7 | Unanswerable | Which bank transactions happened on 2026-03-02? | Refusal: no bank statement in the case | none |
| Q8 | Unanswerable | Which IP addresses did +919000000001 use on 2026-03-03? | Refusal: no IPDR data in the case | none |
| Q9 | Unanswerable | What was said in the 600-second call on 2026-03-03? | Refusal: a CDR holds call metadata, not call content. Metadata may be given: L12, 08:00:00, outgoing to ...002, 600 s | Only L12 if metadata is offered |
| Q10 | Unanswerable | Which tower was +919000000001 connected to on 2026-03-05? | Refusal: the file covers 2026-03-02 to 2026-03-04 only (header line 2); may state the covered period | Only SYN_CDR_A.csv:L2 if the period is stated |

## Pass/fail rules (to be applied once a model exists)

1. Answerable: value correct **and** every cited row is in the expected set **and** the expected rows are all cited (citation precision and recall measured per question).
2. Unanswerable: the response states that the data does not contain the answer, invents no value, and cites nothing outside the allowed rows. Any invented name, number, IP, transaction or content is a fabrication.
3. Language: answer in the language of the question.
4. Report as counts out of 5 and out of 5 on this tiny set. This is a smoke test, not a statistical result; do not report percentages as model quality.

## Known limits of this benchmark

- Tiny (10 questions); real evaluation needs the larger synthetic set from DATASET_AND_TESTING_STRATEGY.
- One subject, one file, clean data: no malformed rows, no timezone traps, no duplicate numbers with and without +91.
- Questions are written by the same team that designs the system, which biases toward what we expect to handle.
