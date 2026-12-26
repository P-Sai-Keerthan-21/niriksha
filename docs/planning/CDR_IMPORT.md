# CDR_IMPORT

Import of call detail records as built (FR-5.1, FR-5.5, FR-5.6). Code: `backend/app/parsers/`, `backend/app/investigation/import_repository.py`, migration `0004_cdr_import.sql`. Parser version: `CDR_1`.

**Verified on synthetic files only.** The one agreed layout is `benchmark/SYN_CDR_A.csv`. The other column names and call types below are common wordings that we chose. No real operator file has been tried (OQ-4), so this is not a claim to support any telecom provider's format.

## 1. Accepted files

| Property | Rule |
|---|---|
| State | Confirmed by the officer, record type CDR, detected as delimited text |
| Format | CSV, or text separated by `;`, tab or `\|`. The extension does not matter |
| Encoding | UTF-8, UTF-16 with a byte order mark, otherwise Windows-1252 with the warning `ENCODING_ASSUMED` |
| Header | Within the first 50 lines. The first line with at least three known column names is the header; lines above it are metadata |
| Record | One physical line. A quoted field cannot contain a line break; such a line is rejected and never hides the next one |
| Limits | 1 GiB, 1,000,000 rows, 20,000 characters per line |

Excel files (`.xlsx`, `.xls`) are recognised by the scan but cannot be imported yet, although FR-5.1 requires them.

## 2. Columns

Names are compared without case, punctuation or `CamelCase`, so `Duration(Sec)`, `duration_sec` and `DurationSec` are the same.

| Field | Needed | Accepted names |
|---|---|---|
| Calling number | yes | calling number / no / party / party number, caller, caller number, A party, A party number / no, A number |
| Called number | yes | called number / no / party / party number, B party, B party number / no, B number |
| Date and time | yes, in one column | call datetime, call date time, date time, datetime, call start time, start datetime, start date time |
| Date, and time | or in two | call date, date, start date; and call time, time, start time |
| Duration | yes | duration sec / secs / seconds / s, call duration sec / secs / seconds, duration in seconds, dur s, dur sec; duration and call duration with the warning `DURATION_UNIT_ASSUMED` |
| Call type | no | call type, call direction, service type, type of call |
| IMEI, IMSI | no | IMEI, IMSI, each also with number / no |
| Cell ID | no | cell ID, first cell ID, CGI, first CGI, cell global ID |
| Tower location | no | tower location, tower, tower address, cell site location, first cell address |

- A missing needed column fails the import with `MISSING_COLUMN` and the field's name. A duration in minutes is not recognised, so it can never be read as seconds.
- Two columns for the same needed field fail with `AMBIGUOUS_COLUMN`. For an optional field, neither is used and `COLUMN_AMBIGUOUS` is counted.
- Other columns, such as an operator's reference, are not interpreted. Their text is kept with each row and counted as `COLUMN_NOT_RECOGNISED`.

## 3. Values

The original text of every cell is stored beside the normalised value.

| Field | Rule |
|---|---|
| Phone number | Indian mobile numbers become `+91` and ten digits; other numbers keep their 3 to 15 digits. Masked, decimal (`9190.0`), scientific (`9.19E+11`) and alphabetic values are rejected, never repaired |
| Duration | Whole seconds, or `HH:MM:SS`. Empty is allowed only for an SMS. More than 24 hours is kept with a warning |
| Call type | `VOICE_OUT`, `VOICE_IN`, `SMS_OUT`, `SMS_IN`. Anything else is left empty with `CALL_TYPE_UNKNOWN`, including call forwarding, whose operator wording we do not know (FR-8.4) |
| IMEI, IMSI | 14 to 16 and 14 to 15 digits. Otherwise empty with a warning; the row is kept |

### Timestamps

Stored as an exact moment (UTC inside PostgreSQL) with one-second precision.

| Topic | Rule |
|---|---|
| Dates | `2026-03-02`, `02-03-2026`, `02/03/2026`, `02.03.2026`, `02-Mar-2026`. Two-digit years are rejected |
| Times | `09:10:00`, `09:10` (warning `TIME_WITHOUT_SECONDS`), either with AM or PM |
| Day or month first | Day first, as in India. If a date fits only month first and none proves day first, the file fails with `DATE_ORDER_UNCLEAR`. If nothing proves either, `DATE_ORDER_ASSUMED`. If both occur, `DATE_ORDER_MIXED`. The two warnings count the dates that could be read both ways |
| Time zone | An offset in the value is used. Otherwise Indian Standard Time, with `TIME_ZONE_ASSUMED` unless the lines above the header say IST or +05:30. If they say UTC or GMT, the file fails with `TIME_ZONE_NOT_SUPPORTED` |

## 4. What happens to each line

Every line after the header that has content is counted exactly once: **read = imported + rejected + duplicate**. The database refuses a summary whose counts differ from the stored rows. Empty lines are counted as `EMPTY_LINE` only.

Reasons for rejection: `MISSING_VALUE`, `INVALID_PHONE_NUMBER`, `INVALID_TIMESTAMP`, `INVALID_DURATION`, `WRONG_COLUMN_COUNT`, `MALFORMED_ROW`, `INVALID_CHARACTER`, `LINE_TOO_LONG`. The first problem found is recorded, with the line number and field. The text of the line is stored in the database, but the API lists only number, reason and field. A line that is too long is recorded without its text.

Reasons for a failed file: `HEADER_NOT_FOUND`, `MISSING_COLUMN`, `AMBIGUOUS_COLUMN`, `DATE_ORDER_UNCLEAR`, `TIME_ZONE_NOT_SUPPORTED`, `ENCODING_NOT_SUPPORTED`, `FILE_TOO_LARGE`, `TOO_MANY_ROWS`, `EVIDENCE_CHANGED`, `NO_VALID_ROWS`. A failed file leaves no call records. It becomes FAILED and can be confirmed and tried again.

## 5. Duplicates, repeats and changed files

| Situation | Result |
|---|---|
| Two lines identical in every cell | The first is imported; the others are listed as `DUPLICATE_ROW` with the first one's line number. A difference in any column, recognised or not, makes them separate calls |
| Importing the same evidence again | Refused. An imported file is PROCESSED and cannot be confirmed again |
| A copy of the file under another name | Refused within the case, also when both are imported at the same moment. Another case is independent |
| The same call in a different file | Normal, for example when both parties' records are obtained. Both are kept, because both are evidence. `CALL_ALSO_IN_OTHER_FILE` counts them. **Analysis must not count such a call twice**; how the queries do this: `CDR_QUERIES.md` |
| The file was changed and scanned again | The new version is new evidence. Its import stops with `earlier_version_imported` until the officer chooses `replace_earlier_version`. The earlier records are then marked as superseded, not deleted |
| The file changed after the scan, or during the import | `EVIDENCE_CHANGED`; nothing is kept. The bytes that are parsed are hashed while being parsed and compared with the registered hash |

## 6. Storage

| Table | One row for | Main columns |
|---|---|---|
| `import_runs` | each attempt | evidence, SHA-256, parser version, officer, start and end, status, counts, warnings, header line, the file's column names, `superseded_by` |
| `cdr_records` | each call | `source_row` (line number), normalised values, warnings, `source_values` (all original cells) |
| `import_rejects` | each line that was not imported | `source_row`, reason, field, `duplicate_of`, `source_values` |

- **Provenance:** record to run to evidence to hash, enforced by foreign keys that include the case. The run's hash must be the registered hash of its evidence.
- **One transaction** covers the records, the summary, the file's status and the audit event. After a crash nothing remains, the file is still CONFIRMED, and the import can be repeated. The status PROCESSING is therefore never visible.
- **Isolation:** row-level security on all three tables, on top of the service's own check. Rows are inserted in batches because PostgreSQL does not support `COPY FROM` with row-level security.
- **Finished means final:** the application can add rows only while the run is running, and cannot change or delete them. A finished run accepts one change, `superseded_by`, once.
- **Rule for every query on calls:** use only runs with status SUCCEEDED and no `superseded_by` (`CURRENT_RUN` in `import_repository.py`).
- **Audit:** one `EVIDENCE_IMPORTED` event per attempt, with counts and codes only.

## 7. Import summary

`POST /cases/{case}/evidence/{evidence}/import` with `{"replace_earlier_version": false}` answers with the summary. A file that cannot be imported also gives a summary, with status FAILED.

| Field | Meaning |
|---|---|
| `case_id`, `evidence_id`, `original_filename`, `relative_path`, `source_sha256` | What was imported |
| `started_at`, `finished_at`, `parser_version`, `imported_by` | When, how, by whom |
| `status`, `failure_code`, `failure_fields` | Outcome |
| `rows_read`, `rows_imported`, `rows_rejected`, `rows_duplicate` | Lines, see section 4 |
| `warning_count`, `warnings` | Total, and count per code |
| `reject_reasons`, `sample_rejects` | Count per reason, and the first three lines of each |
| `superseded_by` | The import that replaced this one |

## 8. Known limitations

- No real operator layouts. Excel, PDF and the other record types are described in `EVIDENCE_IMPORT.md`.
- Alphabetic SMS senders are rejected, because a caller must be a number. They stay visible as rejected lines.
- The import runs inside the request, not as a background job. There is no progress display or cancel.
- If a file is changed back to an earlier version that was already replaced, that version cannot be imported again.
- Numbers are not entered in `entities`. Links between cases are found directly in the imported records.
- The numbers used here for performance are in `backend/README.md`, "Importing call records".
