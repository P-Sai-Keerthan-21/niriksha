# CDR_QUERIES

Fixed questions about imported call records, as built (FR-8.1 for calls, FR-8.2). Code: `backend/app/investigation/query_models.py`, `query_repository.py`, `query_service.py`, `backend/app/routes/queries.py`. No language model is involved, and no database change was needed.

**Verified on synthetic data only.**

## 1. Questions

All routes begin with `/cases/{case}/queries`. All use POST except `import-quality`, so that a searched number never appears in a URL. They change nothing except the audit log.

| Route | Answer | Body |
|---|---|---|
| `number-summary` | Calls, incoming, outgoing, voice and SMS counts, total duration, number of contacts, active days, first and last call | filter with `number` |
| `contacts` | The other numbers, most calls first | filter with `number` |
| `calls` | The calls, oldest first, each with its lines in the evidence | filter |
| `days` | Calls per calendar day. `?busiest_first=true` changes the order | filter |
| `shared-numbers` | Numbers in two or more evidence files of the case | `start`, `end` |
| `import-quality` | Lines read, imported, rejected and duplicate, with reasons, over the files in use | none |
| `record-sources` | Original lines of given records: file, SHA-256, line number, column names and cells | `record_ids`, up to 100 |

Lists take `?limit=` (1 to 500, default 100) and `?offset=` (up to 1,000,000). `result_count` always counts all results, not only the page.

## 2. Filter

| Field | Rule |
|---|---|
| `number` | Normalised like imported numbers, so `90000 00001` finds `+919000000001` |
| `contact` | The other party. Needs `number` |
| `direction` | `INCOMING`, `OUTGOING` or `SELF`, seen from `number` |
| `kind` | `VOICE`, `SMS` or `UNKNOWN` |
| `start`, `end` | Date and time. The start is included, the end is not. Without an offset it is Indian time. A date alone is refused, because it is unclear whether an end date includes its day |
| `daily_from`, `daily_to` | Hours of the day, such as `23:00` to `05:00`. May span midnight |
| `evidence_id` | Only this file |

An unknown field is refused, because a misspelt filter would silently widen the search.

## 3. What counts as a call

- **One call in several files is counted once.** Lines with the same two numbers, start and duration are the same call. All its lines are returned with it.
- **Repeats inside one file are separate calls.** If a file has two different lines with the same numbers, start and duration, for example two messages in one second, both count. The import has already removed identical lines.
- `call_count` gives calls and `record_count` gives lines. They differ when files overlap.
- **If two files give the same call with different times or durations, it counts twice.** Operators' clocks may differ by a second. We do not guess.
- **Direction follows the columns:** the caller made the call. If one file shows a number as the caller of both incoming and outgoing calls, or as the called party of both, the answer says `DIRECTION_UNCERTAIN` and names the file. Some operators may put their customer in the first column and give the direction only as a type.
- Only current imports are searched. Replaced versions are not, but their records can still be looked up by id.

## 4. Every answer contains

| Field | Meaning |
|---|---|
| `query`, `description`, `case_id`, `filter` | What was asked, after normalisation |
| `basis` | Always `OBSERVED_RECORDS`: counted from records, nothing inferred |
| `result_count`, `call_count`, `record_count`, `limit`, `offset`, `has_more` | Size |
| `results` | The answer |
| `evidence_sources` | Each file behind the answer: evidence id, import id, name, path, SHA-256, number of lines |
| `searched` | Number of files that could have contributed, and their first and last call |
| `limitations` | Code, text, and where useful a count and the files concerned |

**From a total to its records.** `calls` with the answer's `filter` returns exactly the calls behind it. Each contact, day and file in a list carries a `supporting_filter` for the same purpose. Imported rows never change; if a file is replaced in between, the import id in `evidence_sources` differs. `record-sources` then shows the original lines. References come from stored rows only.

| Limitation | When |
|---|---|
| `ONLY_IMPORTED_FILES` | Always |
| `NOT_PROOF` | Contacts and shared numbers: contact is a lead, not evidence of an offence |
| `NOTHING_FOUND`, `NO_IMPORTED_CALLS` | Empty answers. No record does not mean no call |
| `PERIOD_NOT_COVERED` | Part of the period lies before the first or after the last imported call |
| `REJECTED_LINES` | Lines of the searched files that could not be imported |
| `SAME_CALL_IN_SEVERAL_FILES` | Lines left out of the count because another file has the call |
| `CALL_TYPE_MISSING`, `DURATION_MISSING` | Calls without this value |
| `DIRECTION_UNCERTAIN`, `REPLACED_RECORDS`, `SERVICE_NUMBERS_INCLUDED` | See above; service numbers occur in many files |

## 5. Security

- The case is authorised in the same transaction as the query, and row-level security repeats the check as `tnpg_app`.
- The SQL text is fixed. Every value is a bound parameter; a filter only chooses between fixed conditions.
- A file or record of another case is refused exactly like one that does not exist.
- One `CASE_QUERIED` event per answer, with the question type and number of results. Refusals are recorded too. Searched numbers are not, so the audit log does not show which number was asked about.
- A query is stopped after 60 seconds, with the code `too_slow`.

## 6. Benchmark

Questions 1 to 5 of `BENCHMARK_CDR_SYNTHETIC_v0.md` give the expected values and exactly the expected lines, as an automated test. This checks the queries, not a language model; none exists yet.

## 7. Known limitations

- Call records only. No subscriber names, bank or internet records.
- "Shared numbers" covers one case. Links between cases (FR-2.4) do not include imported calls yet.
- No detection of night activity or spikes as a finding (FR-8.4). The filters only list calls.
- Deep pages of very large lists cost as much as the whole list, see `backend/README.md`.
- Days without calls are not listed.
