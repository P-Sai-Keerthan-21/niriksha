# CITATION_VERIFICATION

How a drafted answer is checked against the evidence, as built (ENH-001, serving FR-7.3, FR-7.4, FR-8.6, FR-15.4). Code: `backend/app/investigation/answer_models.py`, `answer_text.py`, `answer_service.py`, `backend/app/routes/answers.py`. It covers call records. No language model takes part in the check, and the database schema is unchanged. Since T11 the assistant's facts pass through it (`T11_LOCAL_AI_DESIGN.md`).

**Verified on synthetic data only.**

```
T9 query results  ->  draft (from the assistant's code or an investigator)  ->  verifier  ->  checked answer
                      untrusted                                   database lookups and recalculation
```

## 1. The main rule

Code can check values, not the meaning of a sentence. "A did not call B" contains the same values as "A called B". Therefore:

- A factual claim must state **in fields** what it asserts. The fields are checked, not the sentence.
- For a verified claim, code writes a `statement` from the checked values. **Show `statement` as the fact.** The drafted `text` is returned for comparison and is never proven, even if the claim is VERIFIED.
- `summary` holds the statements of VERIFIED claims and nothing else.

## 2. Citation

| Field | Checked against |
|---|---|
| `case_id` | The case of the request |
| `record_id` | A call record of this case |
| `evidence_id`, `run_id` | The file and import of that record |
| `original_filename`, `evidence_sha256` | The recorded name and hash of that version of the file |
| `source_row` | The line number of that record |
| `quoted` (optional) | Fields of that record, such as `{"duration_seconds": 90}` |
| `operation` | Must be a query that returns lines: `CALLS`, `NUMBER_SUMMARY` or `RECORD_SOURCES`. Information only; whether that query was really run is not checked |

All parts except `quoted` are required. One false part makes the citation invalid. The backend function `cite()` builds citations from T9 results.

A valid citation comes back with a `source` filled only from the database, including a `label` such as `SYN_CDR_A.csv:L4`, the `reference` `case:{id}/file:{id}/cdr_records:{id}` and `is_current`. An invalid citation has no `source`.

## 3. Claims

| `kind` | Fields | Can become VERIFIED |
|---|---|---|
| `OBSERVED_FACT` | `facts`: fields of one call record | Yes, if every cited line contains every value |
| `CALCULATED_SUMMARY` | `metric`, `filter` (as in `CDR_QUERIES.md`), `value` | Yes, if T9 calculates the same value again |
| `HYPOTHESIS` | none | Never |
| `INVESTIGATOR_CONCLUSION` | none | Never, and refused if AI drafted it |

Metrics: `CALLS`, `INCOMING`, `OUTGOING`, `VOICE`, `SMS`, `TOTAL_DURATION_SECONDS`, `CONTACTS`, `ACTIVE_DAYS`, `FILES`, `FIRST_CALL_AT`, `LAST_CALL_AT`, `TOP_CONTACT`, `BUSIEST_DAY`. Without a number in the filter only `CALLS`, `ACTIVE_DAYS` and `BUSIEST_DAY` are possible. At most 20 claims with 50 citations each.

## 4. Status

A claim gets the worst status that any check gives it. `explanation` lists the reasons as code and text.

| Status | When |
|---|---|
| `VERIFIED` | All checks passed |
| `NOT_VERIFIABLE` | An opinion with genuine citations |
| `PARTIALLY_SUPPORTED` | Some cited lines agree and others do not; a value is missing in the line; other records contradict it; first place is shared; direction is uncertain; the evidence version was replaced; some citations are unrelated; nothing was found but lines were rejected; the wording has an unchecked number |
| `UNSUPPORTED` | No citation; a value differs from the line or from the recalculation; no citation is related; no data; nothing was found but the period is not covered; the wording judges, guesses or explains; the files changed during the check |
| `INVALID_CITATION` | At least one citation is not genuine, or the filter names a file that is not in the case |

Details:

- **A value that contradicts the line makes a fact UNSUPPORTED,** even if its other values are right.
- **Contradictory records** are two lines with the same two numbers and the same second, but another duration or swapped caller and called party. Messages are left out, because several can be sent in one second. A fact is affected only if it states the disputed field; a total, only if the metric is distorted by it.
- **Summaries need at least one related citation,** except when the result is 0. Not every line must be cited, because the recalculation covers all of them. `supporting_filter` returns every line.
- **Wording:** every number, date and time in `text` must be one of the checked values. Words such as "guilty", "suspicious", "probably" or "because" are refused in factual claims.

## 5. Checked answer

`outcome` is `ANSWERED` (every factual claim verified), `PARTLY_ANSWERED` (some support) or `REFUSED` (no factual claim has support; opinions alone are not an answer). The answer also has `refusal`, `summary`, `claims`, `status_counts`, `missing_evidence`, `limitations` and `queries` (each executed query with its filter, counts, coverage and files).

| Situation | Result |
|---|---|
| Draft without claims | `REFUSED`, code `NO_CLAIMS` |
| Nothing supported | `REFUSED`, code `NOT_SUPPORTED_BY_EVIDENCE` |
| No matching records, period covered | A total of 0 can be verified, with `NOTHING_FOUND` in `missing_evidence` |
| No matching records, period not covered | `UNSUPPORTED` |
| Unknown record or evidence id | `INVALID_CITATION` |
| User may not open the case | 403 for the whole request, as everywhere |
| Database error | No answer at all, never a partly checked one |

## 6. Route

`POST /cases/{case}/answers/verify` with `{"claims": [...]}`. Requests from here count as drafted by an investigator. The assistant's drafts are checked inside the backend with `AnswerService.verify(..., origin=Origin.AI)`; the origin is not a field of the request.

## 7. Security

- The case is authorised before any work and again in the transaction that reads the citations. Row-level security repeats it as `tnpg_app`.
- A record of another case gives exactly the same answer as an invented one.
- No SQL is accepted. Values are bound parameters, and unknown fields are refused.
- One `ANSWER_CHECKED` audit event holds the origin, outcome and counts. Each recalculation is audited as a T9 query. No numbers, names or wording are stored or logged.

## 8. Tests

`tests/test_answer_text.py` and `tests/test_answer_integration.py` (real PostgreSQL): benchmark questions 1 to 5, every metric, each part of a citation forged in turn, false facts and totals, contradictions, replaced evidence, incomplete data, isolation, revoked access and database failures. Counts and dates of runs are in the task reports, not here.

## 9. Known limitations

- **It checks references and values, not whether the reasoning is sound.** Negations and number words such as "nine" or "never" in the drafted `text` are not understood. That is why `statement` exists.
- The word list for judgements is English only and incomplete. Tamil words need review by a Tamil speaker. An unlisted word can pass, but it never reaches `statement`.
- Numbers in wording must use digits. English month names are understood, Tamil ones are not, so such a sentence is marked down, not accepted.
- The hash is compared with the recorded one. The original file is not read again; `POST /cases/{id}/evidence/{id}/verify` does that.
- Contradictions are found only for the same second. Clocks that differ by a second are not recognised.
- Checking a total takes as long as calculating it. Measured on the development computer with 300,000 synthetic calls that all belong to one number: about 5 to 6 seconds, most of it the T9 summary. An ordinary number took under 0.3 seconds.
- Call records only. Records of linked cases cannot be cited yet (FR-7.3 also asks for these).
- Checked answers are not stored. That is proposed as T12 (ENH-002, `AGENTIC_AI_DESIGN.md` section 4).
