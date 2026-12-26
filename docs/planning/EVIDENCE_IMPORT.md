# Evidence import: all record types

`CDR_IMPORT.md` describes the import of call records and the rules that hold for every type: hashes, one transaction, rejected lines, duplicates, replaced versions. This document adds what is different for the other types and formats.

**No real operator or bank file was available.** The column names are common wordings. Every new real layout must be tried and, if needed, added to the names in `app/parsers/`.

## 1. What can be imported

| Record type | CSV, TXT | Excel (XLSX, XLS) | PDF with text | Table | Parser version |
|---|---|---|---|---|---|
| Calls (CDR) | yes | yes | yes | `cdr_records` | in `cdr.py` |
| Internet sessions (IPDR) | yes | yes | yes | `ipdr_records` | `IPDR_1` |
| Subscriber forms (CAF) | yes | yes | yes, as table or as form | `caf_records` | in `caf.py` |
| Bank statements | yes | yes | yes | `bank_records` | `BANK_1` |

Scanned PDFs and pictures get the status "needs OCR" and cannot be imported.

## 2. Reading Excel and PDF safely

Excel and PDF files are complicated and come from outside, so they are opened in a separate process (`app/parsers/table_child.py`) with these limits: memory, processor time, no further processes, and an end if it stays silent. It sends lines of text back. If it crashes, only this file fails. Macros and links are never followed. The hash is checked on the bytes that are parsed.

- **Excel:** the first sheet with a recognisable header is read. Other sheets are reported as `OTHER_SHEET_NOT_READ`. Long numbers that Excel may have rounded are marked, not trusted.
- **PDF:** a text belongs to the column under whose name it stands. If that is not clear, the line is rejected with `COLUMN_UNCLEAR`; nothing is guessed.
- **Source:** a record keeps the line or row number and also the sheet or page (`source_place`).

## 3. Rules per type

| Type | Needed | Worth knowing |
|---|---|---|
| IPDR | start time and at least one address | An address is checked. Private and public addresses are kept apart |
| CAF | mobile number | A form is read as label and value. Fields that are missing stay empty |
| Bank | date, and debit and credit or an amount with direction | Money is stored in whole paise. A date without a clock time is marked with `has_time = false`, so no time is invented. Reference numbers are read from UPI, NEFT and RTGS texts only if exactly one fits |

A form that a bank or operator writes in Tamil has not been tested.

## 4. The same record in two files

Both are kept, because both are evidence. The import reports `CALL_ALSO_IN_OTHER_FILE` or `RECORD_ALSO_IN_OTHER_FILE`, and every search counts such a record once.
