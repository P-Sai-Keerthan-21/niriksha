# NIRIKSHA: architecture v1.0

Approved on 22 December 2026 and still valid. The full design is in `docs/planning/SYSTEM_ARCHITECTURE.md`; this page shows how it was built. Changes are in `ARCHITECTURE_CHANGE_PROPOSALS.md`.

```
Electron main process        starts and stops the sidecar, holds the launch and session tokens
  |-- window (React)         no network, no files, no tokens; asks the main process through a fixed list of requests
  |
  '-- sidecar (FastAPI)      127.0.0.1, random port, launch token
        |-- auth             login, lock, users, audit export
        |-- cases, evidence  folder, scan, hashes, confirmation (reads evidence, never writes)
        |-- parsers          Excel and PDF in a separate process with limits
        |-- analysis         fixed database queries: profile, links, timeline, leads, next steps
        |-- answers          checks every statement against the original lines
        |-- assistant        turns a question into one of seven searches
        |-- documents        reports, letters, email drafts
        |-- PostgreSQL       127.0.0.1:55432, restricted role, row-level security
        '-- Ollama           own process, 127.0.0.1, cloud functions switched off
```

## Rules that the code enforces

| Rule | Where |
|---|---|
| The model only chooses a search. It gets no database, no SQL and no evidence text | `app/assistant/planner.py`, `tools.py` |
| Code writes every answer, and each statement is checked again | `answer_service.py`, `answer_text.py` |
| An officer sees only own and assigned cases | `access.py`, and row-level security in the database |
| The audit log can only grow | triggers and grants in `migrations/0001` |
| Evidence is opened for reading only | `evidence_files.py`, `source_file.py` |
| Administrators see no case data | role check in every route, row-level security |
| Leads are leads | texts in `analysis_text.py` |

## Data

11 migrations in `backend/migrations`. The owner role runs them; the application role cannot. Each file says at its top how it is undone.
