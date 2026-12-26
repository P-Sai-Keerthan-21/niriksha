# NIRIKSHA Backend

FastAPI process that owns the local PostgreSQL server and serves the desktop
app on 127.0.0.1. Python 3.12.

## Documents

| Topic | File |
|---|---|
| Import of records | `docs/planning/CDR_IMPORT.md`, `EVIDENCE_IMPORT.md` |
| Demonstration data (`python -m scripts.make_demo_data ..\synthetic-data`) | `docs/demo/DEMO_DATASET_GUIDE.md` |
| Test results | `docs/testing/FINAL_TEST_REPORT.md` |

Speed with 100,000 calls: `python -m scripts.test_cluster -m tests.perf_measure result.json`.

Package: build `tn-sidecar.exe` as described in `packaging/tn-sidecar.spec`, then run
`npm run dist` in `desktop/`. The result is not signed, so Windows Smart App Control may
block it. Do not switch that protection off.

## Setup and tests

Run from `backend/`:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.lock
.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

`requirements.txt` holds the direct runtime dependencies, `requirements-dev.txt`
adds the test client, and `requirements.lock` pins everything, test packages
included.

This skips the tests that need PostgreSQL. All tests, or only some modules:

```powershell
.venv\Scripts\python.exe -m scripts.run_tests
```

For the database tests, `scripts/test_cluster.py` makes a second PostgreSQL server in a
temporary folder, with its own passwords and invented data, and removes it at the end. It
uses port 55432 like the real one, because the program accepts no other, so it refuses to
start while NIRIKSHA is open. `TN_PG_INTEGRATION=1` alone is not enough: the tests stop
unless they find the mark of this temporary folder.

The database driver uses the signed `pgsql\bin\libpq.dll` (`app/db/driver.py`). Without that
file the program does not start; it never takes another `libpq.dll` of the computer.

End-to-end check (**starts and stops the real cluster**, runs only `SELECT 1`):

```powershell
.venv\Scripts\python.exe scripts\check_sidecar.py
```

`python -m app.server` refuses to run in a terminal, because it would print the
launch token there. It must be started by a parent process.

## Database roles

| | `tnpg_owner` | `tnpg_app` |
|---|---|---|
| Purpose | Owns all objects, runs migrations, manages permissions | Everything the API does |
| Used by | `app.db.admin` only, as a separate process | The connection pool |
| Credential file | `config\db-owner.secret` | `config\db-app.secret` |
| Privileges | Superuser | See below |

The API never reads the owner credential and never imports `app.db.admin`. If
`tnpg_app` cannot log in, startup fails; there is no fallback.

`tnpg_app` may:

- connect to the `tn_investigation` database, and no other
- use the `app` schema, and no other
- `SELECT` and `INSERT` on every table the owner creates in `app`
- use the sequences behind those tables

**Migrations must grant `UPDATE` or `DELETE` explicitly**, per table, for
example `GRANT UPDATE ON app.cases TO tnpg_app`. The default is add-only so that
a new audit table can never be editable by accident. A table the API must not
read or add to needs an explicit `REVOKE`, or its own schema. New functions are
not executable by `tnpg_app` until granted.

### Commands

Run from `backend/`. Each starts PostgreSQL if needed and stops it afterwards.

```powershell
.venv\Scripts\python.exe -m app.db.admin first-run
.venv\Scripts\python.exe -m app.db.admin provision
.venv\Scripts\python.exe -m app.db.admin migrate
.venv\Scripts\python.exe -m app.db.admin create-admin
.venv\Scripts\python.exe -m app.db.admin verify-audit
.venv\Scripts\python.exe -m app.db.admin verify
.venv\Scripts\python.exe -m app.db.admin rotate-app-password
```

- **`first-run`** sets up a computer that has no database yet, and afterwards does
  what `provision` and `migrate` do. It never replaces an existing database folder.
- **`provision`** creates the role, database, schema and grants, or restores
  them to the baseline. It is safe to repeat and never replaces a password. If
  the role exists but its credential file is missing, it stops and says so.
- **`migrate`** applies pending schema migrations as the owner. Run it after
  `provision`, and after every update that brings a new migration.
- **`create-admin`** adds an administrator and asks for the password without
  showing it. Needed once for the first login, and as the way back in if every
  administrator forgets their password.
- **`verify-audit`** checks the audit log's hash chain.
- **`verify`** lists every deviation from the baseline and changes nothing.
- **`rotate-app-password`** saves the new password as `db-app.secret.new`, sets
  it, proves that it logs in, then replaces the old file. Close the app first.
  If it is interrupted, run it again: it finishes with the same new password.

### Migrations

Files are `migrations/NNNN_name.sql`, numbered without gaps. Each runs in one
transaction together with its entry in `migration.history`, so a failure leaves
the schema unchanged. The sidecar never migrates: it refuses to start if the
schema version is not the one it expects.

To add one: create the next file, raise `SCHEMA_VERSION` in
`app/db/connection.py`, and in the same file revoke and grant permissions for
each new table and enable row-level security if it has a `case_id`. Write
`@APP_ROLE@` for the restricted role. Never edit a file that has been applied;
its checksum is verified.

There are no automatic down-migrations. To undo a change that lost nothing, write
a new migration that reverses it. Statements that can destroy data are refused
unless `--allow-destructive` is given; back up with `pg_dump` first, because
restoring that backup is the only way back.

The sidecar and these commands cannot run at the same time. The second one stops
with "another NIRIKSHA process is using the database". The lock is
`instance.lock` in the application data folder; Windows releases it when the
process ends, even if it is killed.

### Server settings and logs

The approved settings (`REQUIRED_SETTINGS` in `app/db/config_check.py`) are
passed on PostgreSQL's command line at every launch, so no configuration file
can override them. The API and `verify` then ask the server what it is using,
and the API refuses to start if anything differs.

PostgreSQL error messages quote the value that caused them, which could be case
data. The server therefore does not log failed statements; startup, shutdown,
connections and failed logins are still logged. The sidecar logs an exception's
type and location, never its text. **To debug a failing query, reproduce it with
synthetic data**, because the logs will not contain it.

API sessions stop a statement after 60 seconds, a lock wait after 10 seconds,
and an idle transaction after 60 seconds. An import runs many short statements, so
it does not need higher limits.

### How credentials are protected

- Passwords are random, encrypted with DPAPI for the current Windows user, and
  only the encrypted form is written to disk. New credential files are readable
  only by that user and SYSTEM.
- PostgreSQL is sent a SCRAM verifier, not the password, and that statement is
  kept out of the server log.
- There is no owner password rotation yet.

### Limitations

- Any program running as the same Windows user can decrypt both credentials,
  the owner's included. DPAPI protects against other users and copied disks.
- PostgreSQL lets every role change its own password and session settings, and
  read catalog names such as the list of roles and databases.
- Anyone who can modify this folder can run code as you. Keep it writable only
  by your account, SYSTEM and Administrators. The app does not check its own
  files or the PostgreSQL binaries for tampering.
- The owner is a superuser, so the add-only default and any audit trigger bind
  the API, not someone who has the owner credential.

## Investigation layer

`app/investigation/` holds cases, evidence metadata, entities and findings.

| Module | Role |
|---|---|
| `case_operations.py` | Shared by all services: authorise a case in a transaction, record audit events |
| `query_models.py`, `query_repository.py`, `query_service.py` | Questions about calls: filters and answers, SQL, and the operations |
| `answer_models.py`, `answer_text.py`, `answer_service.py` | Checks claims and citations of a drafted answer against the database |
| `service.py` | The operations. Authorises, changes and audits in one transaction. API routes should call only this, `query_service.py` and `answer_service.py`. |
| `access.py` | Decides who may work on which case, and creates the `CaseContext` that queries need |
| `repositories.py`, `import_repository.py` | SQL |
| `audit.py` | Writes audit events with restricted metadata |
| `models.py` | Records, allowed values and status changes |
| `entity_values.py` | Normalisation of numbers, names and addresses |
| `evidence_files.py` | Listing and hashing files, read-only |
| `file_types.py`, `file_probe.py` | What a file is. PDF and Office files are opened in a separate process |

`app/parsers/` turns text into records and knows no database: `source_file.py`
reads and hashes lines, `cdr.py` holds the CDR rules.

Schema, ER diagram, isolation and audit rules: `docs/planning/DATABASE_DESIGN.md`,
section 11.

Case and evidence operations have HTTP routes (below). Entities, findings and the
audit log do not yet. Routes take the user from `app/routes/dependencies.py`,
never from the request.

## Login and users

`app/auth/` holds the logic and `app/routes/` the HTTP layer. Every request needs
two separate things: `X-Sidecar-Token` (this is our application) and
`Authorization: Bearer <session token>` (this is the user).

| Route | Who | Purpose |
|---|---|---|
| `POST /auth/login` | anyone | Returns `session_token` and the session state |
| `GET /auth/session` | logged in | Session state. Does not count as activity, so the UI may poll it |
| `POST /auth/lock`, `/auth/unlock`, `/auth/logout` | logged in | Work while locked |
| `POST /auth/password` | unlocked | Change own password; ends the user's other sessions |
| `GET`, `POST /admin/users` | administrator | List, add |
| `POST /admin/users/{id}/active` | administrator | Activate or deactivate |
| `POST /admin/users/{id}/password` | administrator | Set a temporary password |
| `POST /admin/settings/idle-lock` | administrator | 1 to 480 minutes |

Refusals carry a stable `code` for the UI to translate: `not_logged_in`,
`invalid_credentials` (401), `session_locked` (423), `password_change_required`,
`not_permitted` (403), `conflict` (409), `weak_password`, `invalid_request` (422).

- **Passwords:** Argon2id, 12 to 128 characters, any script. A password set by an
  administrator must be replaced at first login.
- **Wrong passwords:** after 5 in a row the account waits 1 minute, doubling up to
  15. This also covers unlocking, and survives a restart. Every refused login gives
  the same answer, whatever the reason.
- **Idle lock:** after 30 minutes without a request (configurable), the backend
  refuses everything until the password is given. The UI must also cover its screen;
  the backend cannot remove what is already displayed.
- **Sessions** are in memory. Closing the application logs everyone out.
- **Audit:** login, failed login, logout, lock, unlock, and every user change. A
  failed login names the account as the target and has no actor. An unknown typed
  name is not recorded, because people type passwords there by mistake.
- **At least one administrator stays active.** Nobody can deactivate themselves.

To add a route, take `UnlockedSession`, `Investigator` or `Administrator` as a parameter. A test
fails if any route except login and health can be reached without a session.

## Cases and evidence

For investigators only. Someone else's case and a case that does not exist give
the same 403 answer.

| Route | Purpose |
|---|---|
| `GET`, `POST /cases` | List own and assigned cases, latest activity first; create |
| `GET /cases/{id}` | Open (audited) |
| `POST /cases/{id}/status` | OPEN or CLOSED. Owner only |
| `POST /cases/{id}/folder` | Link the one evidence folder and scan it. Owner only, once |
| `POST /cases/{id}/scan` | Scan again |
| `/cases/{id}/evidence/{evidence}/ocr` | `POST` reads a scan page by page, `GET` shows it. Below it: `/stop`, `/review`, and the picture of a page |
| `GET /cases/{id}/evidence` | The inventory |
| `POST /cases/{id}/evidence/confirm` | Choose files for parsing; all or none |
| `POST /cases/{id}/evidence/{id}/category` | Correct the record type |
| `POST /cases/{id}/evidence/{id}/verify` | Hash the original again and compare |
| `GET`, `POST /cases/{id}/assignments`, `POST .../{user}/revoke` | Share a case. Changes are owner only |
| `GET /investigators` | Colleagues a case can be assigned to |

- **The scan** hashes every file, then works out its type from the content. The
  extension is only a hint. Links inside the folder are not followed. One bad file
  never stops the rest.
- **Untrusted files:** PDF and Office files are opened in a separate process with a
  30-second limit. It returns codes, never content. It has no memory limit.
- **The scan answer** lists files whose content changed or that disappeared since
  the last scan.
- **Network paths** (`\\server\share`) are refused, because opening one contacts
  another computer.
- **Not a background job yet.** The request lasts as long as the scan, so the UI
  needs a long timeout. A folder may hold at most 10,000 files.
- **For packaging:** the separate process is started with `sys.executable -c`, which
  a PyInstaller build does not support. This needs its own entry point then.
- **`.xls` files** are recognised, but their record type is not detected yet.

## Importing call records

| Route | Purpose |
|---|---|
| `POST /cases/{id}/evidence/{id}/import` | Import one confirmed CDR file. Body: `{"replace_earlier_version": false}`. Answers with the summary |
| `GET /cases/{id}/imports`, `GET .../imports/{run}` | Summaries of every attempt |
| `GET .../imports/{run}/rejects` | Lines that were not imported: number, reason, field |
| `GET .../imports/{run}/calls` | The records, each with its line number and original cells |

The last two return up to 500 rows a page (`limit`, `offset`). Formats, rules,
codes, duplicates and storage: `docs/planning/CDR_IMPORT.md`.

- **A file that cannot be imported** still answers 200, with `status` FAILED and a
  `failure_code`. A 409 means nothing was tried: `conflict`, `evidence_unavailable`
  or `earlier_version_imported`, which asks the officer for a decision.
- **All or nothing.** Records, summary, status and audit event are one transaction.
- **The import runs inside the request.** Measured on the development PC with
  synthetic rows on 2026-12-22:

| Rows | File | Import | Peak memory of the process |
|---|---|---|---|
| 100,000 | 10.8 MB | 5.3 s | 73 MB |
| 100,000, all also in another file | 10.8 MB | 5.7 s | 86 MB |
| 300,000 | 32.3 MB | 16.1 s | 96 MB |

To change what a file is parsed into, also raise `PARSER_VERSION` in
`app/parsers/cdr.py`. Records keep the version that made them.

## Asking questions about calls

Seven fixed questions under `/cases/{id}/queries`: `number-summary`, `contacts`,
`calls`, `days`, `shared-numbers`, `import-quality` and `record-sources`. These
routes involve no language model. Every answer names its evidence files and limitations.
Filters, counting rules and answer format: `docs/planning/CDR_QUERIES.md`.

### Checking an answer against the evidence

`POST /cases/{case}/answers/verify` takes a drafted answer and trusts nothing in it.
Every citation is looked up in the database, and every total is calculated again.

- **Show `statement` and `summary` as facts, never the drafted `text`.** Code writes the
  first two from checked values. It cannot check the meaning of a sentence.
- **A hypothesis or an investigator's conclusion is never VERIFIED.**
- **A citation from another case** gets the same answer as an invented one.
- **The assistant's facts pass through the same check** (see "Assistant" below).

Citation format, statuses and limits: `docs/planning/CITATION_VERIFICATION.md`.

Measured on the development PC on 2026-12-22: one case with 500,000 synthetic
records in three overlapping files, of which 499,500 involve one number.

| Question | Time |
|---|---|
| Calls or summary of an ordinary number (17 records) | 0.01 s; up to 0.4 s before PostgreSQL has statistics |
| All calls of one day (12,929 records) | 0.05 s |
| One day of the busy number, summary | 0.4 to 0.6 s |
| Contacts of the busy number (20,000 results) | 2.6 to 3.0 s |
| Summary of the busy number | 2.9 to 3.1 s; one run took 8.6 s before statistics existed |
| All calls, any page of 500 | 2.3 to 2.7 s |
| Numbers in several files | 0.5 to 1.3 s |

The existing indexes on number and time serve the selective questions, so no index
was added. The slow ones read nearly every record, where an index cannot help.

When adding a query, measure it both right after an import and after `ANALYZE`.
PostgreSQL misjudges the size of intermediate steps; a first version of
`shared-numbers` with joins ran into the 60 second limit after `ANALYZE`.

## Assistant: questions in ordinary language

`app/assistant/` lets a local model choose **one** of the seven questions above and its
arguments. Code checks the choice, runs the query, builds the facts, and T10 verifies
them. The model never sees evidence, the database or the result, and never writes text
that the officer reads.

| Route | Purpose |
|---|---|
| `GET /assistant/status` | State and model |
| `POST /assistant/prepare` | Load the model in the background. Call it when the chat opens |
| `POST /cases/{id}/assistant/questions` | Body: `question`, optional `selected_record_ids` |
| `POST /cases/{id}/assistant/cancel` | Stops the officer's own running question |
| `GET`, `POST /admin/settings/assistant-model` | List of models; select one (administrator) |

| Module | Role |
|---|---|
| `process.py`, `runtime.py` | Our own Ollama process: started at first use, checked, ended with the sidecar even if that is killed |
| `model_client.py` | The only code that speaks to the model, on 127.0.0.1 |
| `config.py`, `models.json` | The approved models, their digests and the Ollama version. Anything else is refused |
| `planner.py`, `tools.py` | Prompt, and the rules a choice must meet |
| `facts.py`, `service.py` | Facts with citations; the order of steps, time limits and audit |
| `wording.py` | Fixed texts |

- **The screen must show `understood`.** The code checks numbers and written dates against
  the question, but a model can still choose the wrong kind of search.
- **`evaluated` is false:** the configured model serves development only and has not been
  chosen for the product.
- **Needs Ollama 0.40.25** in its usual folder; see `docs/ai/LLM_SETUP.md`. Without it the assistant answers 503
  `ai_unavailable`, and everything else works.
- **Your own Ollama is not touched.** The sidecar's process uses another port, has cloud
  features off, and shares only the folder of downloaded models.
- **Not stored:** questions and answers. The audit log holds codes, never the wording.

The tests use a scripted model. One test starts the real one, on request:

```powershell
$env:TN_MODEL_TESTS = '1'
```

To count how often a model chooses rightly in English, Tamil, mixed and romanised
questions (`evaluation/questions.json`; needs Ollama, no database, downloads nothing):

```powershell
.venv\Scripts\python.exe scripts\compare_models.py
```

`--config` names another model configuration. `--held-out` uses the questions kept for
the final comparison. Results are saved in `evaluation/results/`.

Design, measurements and open steps: `docs/planning/T11_LOCAL_AI_DESIGN.md`.

## Licences of direct dependencies

Read from the metadata and licence files of the installed packages on 2026-12-22.
This is an inventory, not legal advice.

| Package | Licence |
|---|---|
| fastapi | MIT |
| uvicorn | BSD-3-Clause |
| psycopg, psycopg-pool | LGPL-3.0-only. **Needs review before the app is packaged**, because a single-file build must still let the user replace the library |
| argon2-cffi | MIT |
| pypdf | BSD-3-Clause |
| openpyxl | MIT |
| cryptography | Apache-2.0 or BSD-3-Clause, at our choice. No copyleft obligation |

`cryptography` 51.0.1 also contains OpenSSL 4.1.1 and 40 Rust components, listed in
its `sboms` folder. The Rust components are all under permissive licences or offer
one (MIT, Apache-2.0, BSD-3-Clause, Unicode-3.0). That list states no licence for
OpenSSL; its project has used Apache-2.0 since version 3.0. Ship the licence texts
with the installer.

## Contract for Electron (not built yet)

1. The main process spawns the sidecar with stdin, stdout and stderr as pipes.
2. It reads one line from stdout:
   `{"event": "ready", "host": "127.0.0.1", "port": 50123, "token": "..."}`.
   If the process exits first, startup failed; the reason is on stderr.
3. Every request carries the token in the `X-Sidecar-Token` header. Keep the
   token in memory in the main process. Do not write it to disk, a log, a URL,
   an environment variable or a command line.
4. The UI must be served from `app://tn-investigation`, the only allowed origin.
   A `file://` page sends `Origin: null`, which is refused.
5. To quit, close the sidecar's stdin and wait for it to exit. Do not use
   `child.kill()`: on Windows it skips all cleanup.

The token shows that a request comes from the app that launched the sidecar. It
does not identify an officer; login (FR-1) is separate.

## Open lifecycle risks

| Risk | Status |
|---|---|
| Startup ownership race | **Fixed and tested.** Each launch carries a random `cluster_name`, which PostgreSQL records in `postmaster.opts` only after locking the data directory. A sidecar that loses the race fails to start and leaves the other server alone. |
| Parent (Electron) dies | **Handled.** The closed stdin pipe triggers a graceful stop. |
| Sidecar is force-killed | **Open.** Confirmed: PostgreSQL keeps running. The next launch works but treats it as external, so nothing ever stops it until logoff. If the settings approved in this version differ from those it was launched with, the next launch refuses to use it. |
| Recovery of stale ownership | **Open.** The instance lock now provides the first half. Proposed: if a sidecar holds the lock and finds a running server with a `tn-sidecar-` label, the previous owner is dead, so the server can be adopted. |
| First-time owner password | Built in `app/db/setup.py`: `initdb` gets a throwaway password, and the real one is set before the server first runs. Tested only with a stand-in for `initdb`. |
| First run on an officer's PC | `first-run` creates the database folder if there is none, then the role, the database and the tables. **Not yet tried on a second computer.** |
