# NIRIKSHA

**AI-Powered Cybercrime Investigation System**

Developed for TN Police Hackathon 2026 — PS-1.

NIRIKSHA helps an investigating officer to read, search and connect records in a cybercrime case: calls, internet sessions, subscriber forms and bank statements. It runs completely on one Windows computer. Every statement leads to the original line of the evidence.

> **Hackathon prototype, not an official product.** It is not approved, used or endorsed by any police force. Use invented data only.

## What it can do

| Part | Function |
|---|---|
| Cases | Login, two roles, each officer sees only own and assigned cases |
| Evidence | Reads a folder, calculates SHA-256, never changes a file |
| Import | Calls, internet sessions, subscriber forms and bank statements from text, Excel and PDF; printed English scans |
| Analysis | Search, timeline, leads with their rule and sources, links between cases, next steps |
| NIRIKSHA AI Engine | Questions about the records in English and Tamil. A local model chooses the search; code searches, checks and writes the answer |
| Documents | Case report, letters and e-mail drafts. Nothing is sent |
| Audit log | Every action, protected against later changes |

A lead is something to check. It never shows that a person is guilty.

## How it is built

```text
Desktop window (Electron, React)
        |
NIRIKSHA Backend (FastAPI, 127.0.0.1 only)
        |-- T9   seven fixed database searches
        |-- T10  checks every statement about calls against the original lines
        |-- T11  NIRIKSHA AI Engine: question -> one allowed search
        |-- PostgreSQL 18, own process, 127.0.0.1:55432
        '-- Ollama, own process on a free local port, online functions off
```

Electron 45, React 19, TypeScript, Vite, Tailwind 4 | Python 3.12, FastAPI, psycopg 3 | PostgreSQL 18.7 | Ollama 0.40.25. Details: `docs/architecture/ARCHITECTURE_V1.md`.

## Install

Windows 11, 64 bit, tested with an NVIDIA card with 8 GB and 24 GB of RAM. The internet is needed only for these steps. All commands start in the project folder.

1. Install Python 3.12, Node.js 22.12 or newer, and Ollama 0.40.25. Get the model once: `ollama pull gemma4:e4b-it-q4_K_M`.
2. Put the Windows binaries of PostgreSQL 18 (the zip archive of EnterpriseDB) into `pgsql\`, so that `pgsql\bin\postgres.exe` exists. This folder is not in Git.
3. Install the packages:

```powershell
cd backend; py -3.12 -m venv .venv; .venv\Scripts\python.exe -m pip install -r requirements.lock
```

```powershell
cd desktop; npm ci
```

4. Create the database and the first administrator. Choose the password yourself:

```powershell
cd backend; .venv\Scripts\python.exe -m app.db.admin first-run
```

```powershell
cd backend; .venv\Scripts\python.exe -m app.db.admin create-admin
```

These steps were not yet tried on a second computer. **Windows Smart App Control may block unsigned files of the Python packages there.** It did so in a copy of this project (`docs/branding/RENAME_MIGRATION_GUIDE.md`, section 5). Do not switch it off for this program.

## Local AI model

| Model | Use |
|---|---|
| `gemma4:e4b-it-q4_K_M` | Selected, provisional |
| `qwen3.5:9b-q4_K_M` | Alternative, slower |
| `qwen3.5:4b-q4_K_M` | For less graphics memory |

The selected model must be in Ollama before the start; the program never downloads one. An administrator changes it under "Users". **The program accepts only Ollama 0.40.25**, so switch automatic updates of Ollama off. It starts its own Ollama process and does not use port 11434. Setup, states and settings: `docs/ai/LLM_SETUP.md`.

## Start

```powershell
cd desktop; npm start
```

With invented data and without a backend: `npm run start:mock`. The 7-minute demonstration: `docs/demo/DEMO_GUIDE.md`.

## Test

```powershell
cd backend; .venv\Scripts\python.exe -m scripts.run_tests
```

```powershell
cd desktop; npm run typecheck; npm run lint; npm test; npm run e2e
```

The tests use the Python module `unittest`, not pytest. Close NIRIKSHA first: the database tests make their own PostgreSQL server in a temporary folder, on the same port 55432, and remove it at the end. They never open the real database. Results: `docs/testing/MILESTONE_REPORT.md`.

## Security and privacy

- Nothing goes to an online service. All parts listen on 127.0.0.1 only.
- Evidence is opened for reading only. Its text can never become an instruction to the model.
- The model has no access to the database and writes no SQL. It chooses from seven searches, and the backend checks every field.
- Case access is checked in the backend and again in the database.
- The application role of the database cannot change its structure.

Reviews: `docs/security/LLM_SECURITY_REVIEW.md`, `docs/testing/SECURITY_TEST_REPORT.md`.

## Status

Of 75 official requirements (23 December 2026):

| Status | Number |
|---|---|
| Implemented and tested | 59 |
| Implemented, not fully tested | 7 |
| Partially implemented | 9 |
| Not implemented | 0 |

Each one with its test and gap: `docs/requirements/REQUIREMENT_TRACEABILITY_MATRIX.md`. "Tested" means with invented data.

## Known limits

- **No model reached our own accuracy limits.** Gemma chose the right search or refusal in 95 of 120 unseen questions, and after repairs in 101 of 120 others that an AI assistant wrote. In that test it asked back too seldom when a number or a date was missing; this was improved on 26 December, but only measured on questions we wrote ourselves. Read "This was searched" before using an answer.
- Nobody has reviewed the Tamil texts or the list of laws.
- It was not yet run with the network switched off (`docs/testing/OFFLINE_CHECK.md`). During the demonstration it connected only to this computer.
- Loading the model needs about 6 GB of free memory (RAM and page file). Close large programs before a demonstration (`docs/ai/LLM_SETUP.md`, section 7).
- The package is not signed. Windows Smart App Control blocks it; do not switch that protection off.
- No real file of an operator or a bank was available.
- Text recognition reads no Tamil and no handwriting.

**Planned:** better accuracy with a new unseen test, resuming an interrupted import, and summaries of longer conversations.

## Licences of other parts

The project itself has no licence yet: nobody may reuse it without asking. Read from the installed packages on 24 December 2026:

| Part | Licence |
|---|---|
| psycopg, psycopg-pool, fpdf2 | LGPL-3.0, used unchanged |
| Noto Sans, Noto Sans Tamil | OFL 1.1, texts in `backend/app/documents/fonts/` |
| PyInstaller, only for building | GPL-2.0 with an exception for the built programs |
| Other Python and Node packages | MIT, BSD, Apache-2.0, ISC and similar; tqdm and 12 build packages MPL-2.0 |

PostgreSQL, Ollama and the models have their own licences and are not in this repository.

All documents: `docs/README.md`. The name and what stayed under the old one: `docs/branding/PRODUCT_IDENTITY.md`.
