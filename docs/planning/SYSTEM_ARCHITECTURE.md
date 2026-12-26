# SYSTEM_ARCHITECTURE

Status: Architecture v1.0, formally approved 22 Dec 2026 (see ARCHITECTURE_CHANGE_PROPOSAL.md). Requirement IDs from the PDF. Library facts marked (verify) have not been checked against current documentation.

## 1. High-level architecture

```
+------------------------------ Investigator's Windows PC (no network needed) -----------------------------+
|                                                                                                          |
|  Electron main process                                                                                   |
|   |-- starts/stops children, picks free localhost ports, holds per-launch random API token               |
|   |                                                                                                      |
|   |-- Renderer (React + TypeScript UI, Tamil/English labels)                                             |
|   |        | HTTP on 127.0.0.1 + token                                                                     |
|   |-- Backend sidecar (Python, FastAPI)  -------------------------------+                                |
|   |     Auth/RBAC | Cases/Evidence | Parsers | Analysis | Agent | Reports | Audit                         |
|   |        |                  |                                |                                         |
|   |        v                  v                                v                                         |
|   |-- PostgreSQL (bundled, app-managed, 127.0.0.1 only)     Local LLM runtime (127.0.0.1 only)           |
|   |      cases, records, chat, audit                         model files with SHA-256 (FR-15.9)          |
|   |                                                                                                      |
|   +-- App data dir: per-case output folder (generated docs), templates, logs (no case data)              |
|                                                                                                          |
|  Evidence folder (user-chosen, READ-ONLY access, never written)                                          |
+----------------------------------------------------------------------------------------------------------+
```

Everything is bound to 127.0.0.1 (NFR-SEC: no connections from other machines). No component makes outbound calls (FR-14.2/14.3).

## 2. Technology selection

| Layer | Proposed | Alternatives considered | Why, and trade-off |
|---|---|---|---|
| Desktop shell | **Electron** | Tauri; PySide6 (Qt); local web app | Team knows JS/TS; mature; can spawn sidecars; installer tooling. Cost: large install size and memory. Tauri is lighter but needs Rust skills (not evaluated). Qt keeps one language but UI polish and Tamil text layout effort is unknown. |
| UI | **React + TypeScript + Tailwind via Vite** | Next.js (as you proposed) | Next.js's value is server rendering/routing/API routes. Inside Electron we already have a Python backend, so Next.js adds a second Node server and build complexity for no requirement. Vite gives a plain static bundle. Keep Next.js only if the team strongly prefers its file routing (static export would work). **This deviates from your proposal; please decide.** |
| Backend | **Python + FastAPI**, packaged as a sidecar executable | Node/TypeScript backend | Python has the stronger libraries for tabular parsing, PDF, OCR and local-AI tooling. Cost: packaging (PyInstaller or embedded Python; verify) and a larger bundle. |
| Database | **PostgreSQL** (mandated by FR-14.1), bundled binaries started by the app | SQLite (violates FR-14.1) | App-managed child process on a random localhost port with password auth; data dir in app data. Binary sources and licences to verify (reference 12 mentions two binary projects). |
| LLM runtime | **Ollama during development, behind an adapter**; decide packaging runtime after benchmarking (Ollama bundled vs llama.cpp server) | vLLM (server/GPU oriented), direct llama.cpp | Ollama gives structured outputs and tool calling and defaults to 127.0.0.1 (reference 8). It is a separate background service, which complicates "install and run". The adapter lets us switch without touching agent code. |
| Model | Chosen by bake-off (AGENTIC_AI_DESIGN section 8) | Tamil-Llama, Sarvam-1, Qwen3, Gemma 3, others | Do not pre-commit; licence and Tamil quality decide (OQ-8). |
| Agent orchestration | **Custom tool-calling loop (~a few hundred lines)** | LangGraph | One agent, deterministic tools, strict verifier. A graph framework adds dependency and indirection without a requirement for it. Revisit if we need resumable multi-step plans. |
| Tabular parsing | pandas + openpyxl (xlrd for .xls, verify); measure before switching to Polars | Polars | Simplicity first; 100k rows should be fine, but we will measure (NFR-PERF). |
| PDF | pdfplumber (tables) + a text/raster library. PyMuPDF is fast but I believe it is AGPL or commercially licensed (verify before using in a police deployment); pypdfium2 is an alternative (verify licence) | - | Licence risk is real for government deployment. |
| OCR | Tesseract with Tamil + English data (verify), Tier C | - | Optional FR-6. |
| Documents | python-docx or docxtpl for DOCX; PDF renderer with proper Tamil shaping (test early; complex-script rendering is a known risk) | - | FR-12.4 |
| Passwords | Argon2id (equivalent to bcrypt for FR-1.4) or bcrypt | - | "bcrypt or equivalent" |
| Testing | pytest, Vitest, Playwright (Electron mode, verify), a custom AI-eval harness | - | See DATASET_AND_TESTING_STRATEGY |
| Packaging | electron-builder Windows installer bundling Electron app, Python sidecar, PostgreSQL binaries, model files, OCR data, Tamil fonts | Docker | **Docker is not appropriate for officers' machines** (needs Docker Desktop, a separate service, admin rights); use it only for CI/dev. |

## 3. Component architecture

```
UI: Login | Cases | Inventory | Import summary | Chat | Links | Documents | Admin (users, audit, model, export)
        |
API layer (FastAPI routers, auth dependency, role check, audit hook, case-scope check)
        |
 +------+---------+-----------+-------------+------------+-----------+
 | Case/Evidence  | Parsers   | Analysis    | Agent      | Reporting | Audit/Admin
 | scan, hash,    | CDR, IPDR | profiles,   | LLM client | templates | append-only log,
 | inventory      | CAF, bank | correlation | tools,     | DOCX/PDF/ | model registry,
 |                | OCR(opt)  | patterns,   | verifier,  | txt       | anonymised export
 |                |           | entities    | memory     |           |
 +----------------+-----------+-------------+------------+-----------+---------+
        |                                  PostgreSQL
```

## 4. Backend architecture

- Layers: routers -> services -> repositories (SQL) -> PostgreSQL. No SQL in routers.
- Jobs: long operations (scan, parse, OCR) run as jobs with per-item checkpoints so they can resume after restart (NFR-REL). A small in-process worker pool is enough; no message broker.
- Cross-cutting: auth dependency (FR-1), case-scope dependency (the case must belong to the user), audit hook (FR-13.1), model-version stamp (FR-15.9).
- Config: thresholds (idle lock, OCR confidence, call-bank window, night hours, spike rule) in a settings table (configurable per FR-1.4, 6.4, 8.3).

## 5. Database architecture

See DATABASE_DESIGN.md. PostgreSQL with row-level security as defence in depth; an INSERT-only role for the audit table.

## 6. AI architecture

See AGENTIC_AI_DESIGN.md. Principle: **the model plans and phrases; deterministic code retrieves and computes; a verifier checks every claim before the officer sees it.**

## 7. Security architecture

See SECURITY_AND_PRIVACY_PLAN.md. Key points: loopback-only, per-launch API token, backend-enforced roles, read-only evidence access, hash chain on audit log, untrusted-evidence handling for prompt injection.

## 8. Deployment architecture

- One Windows installer (assumption: Windows; OQ-3). Installs the app, the PostgreSQL binaries, the model package, OCR data and Tamil fonts. No internet needed at install or run time (FR-14.3, FR-15.8).
- First run: create the Admin account; initialise the database; verify model file hashes against the registry.
- Updates (model or app) are delivered as offline packages installed by the Admin (PDF: Admin "installs model updates").
- Development and CI may use Docker; production does not.

## 9. Data flow (main workflow)

```
IO picks folder -> scan (read-only) -> hash each file (FR-4.1) -> inventory table
 -> IO confirms subset (FR-3.3) -> classify type (FR-3.4) -> parse -> structured rows with source links (FR-5.5)
 -> import summary incl. rejects (FR-5.6) -> entities indexed for cross-case links (FR-2.4)
 -> IO asks in Tamil/English -> agent calls deterministic tools -> rows + citations
 -> verifier -> answer with citations (or clear "not in the data")
 -> IO requests document -> template + case data -> missing fields asked -> DOCX/PDF/txt saved as a new version
 -> every step written to the audit log
```

## 10. Module dependencies

```
M1 App & Security  <- everything
M2 Case & Evidence <- M3 Parsers <- M4 Intelligence <- M5 Agent <- M6 Reporting
M7 Audit           <- all modules write to it
M5 also reads M4 (tools), M2 (case scope), M7 (model registry)
```

## 11. Risks in this architecture

| Risk | Mitigation |
|---|---|
| Packaging Python + PostgreSQL + model into one installer | Spike in week 1; fall back to a documented setup script for the demo machine if the installer slips (OQ-12) |
| Multi-GB model inside the installer | Ship model as a separate offline package registered by the Admin |
| Electron memory next to the model on a modest PC | Measure; model sizing per FR-15.12 |

## 12. Enhancement addendum 2026-12-22 (approved with Architecture v1.0)

Full reasoning: ARCHITECTURE_CHANGE_PROPOSAL.md. **The core is unchanged:** one local LLM, deterministic tools, code verifier, bundled PostgreSQL, 127.0.0.1 sidecar. Additions are logical components inside existing modules, not new services:
- Provenance helper (ENH-002) in M2/M7; entity store, timeline view and rule-based indicators (ENH-004/005/006) in M4; hardened citation verifier and Tamil-English language layer (ENH-001/003) in M5; analysis-run record (ENH-007) in M7.
- No graph database, no message queue, no additional process. Deployment diagram unchanged.
- Priority: ENH-001/002/003 are P0 (inside mandatory work); ENH-004 to ENH-007 are P1 and start only after BOTH the 10-step prototype milestone is achieved and the agreed P0 acceptance criteria are complete; ENH-008, ENH-009 and ENH-010 (replay, split from ENH-007) are Future scope (ENH-010 pending team confirmation).

## 13. Implementation notes (T3 to T7, 2026-12-22)

These record how approved decisions were built. The architecture is unchanged. Details: `backend/README.md`.

| Topic in this document | As built |
|---|---|
| Section 1: Electron picks ports and holds the token | The sidecar asks Windows for a free port and creates the token, then passes both to Electron over a private pipe. This avoids another program taking the port in between. Electron still holds the token. |
| Section 2: PostgreSQL on a random port | Fixed port 55432 on 127.0.0.1. SCRAM login also authenticates the server, so another program on that port cannot obtain the password. |
| Section 4: long operations as jobs | API database sessions stop a statement after 60 seconds. Bulk imports must raise this for their own transaction. |
| Section 8: first run | Three owner-only steps must run before first use: `app.db.admin provision`, `migrate`, then `create-admin`. |
