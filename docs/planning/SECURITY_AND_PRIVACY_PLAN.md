# SECURITY_AND_PRIVACY_PLAN

Defensive design only. Requirement IDs from the PDF. "Verify" marks library or platform facts not yet checked.

## 1. Assets and trust boundaries

Assets: case data (records, chat, generated documents), evidence files, audit log, model files, credentials.
Boundaries: evidence folder (untrusted content, read-only) | renderer UI | local backend | PostgreSQL | local model runtime | OS and other local users | the development team (only receives anonymised data).

## 2. Controls mapped to requirements

| Concern | Control | Requirement |
|---|---|---|
| Local-only execution | All services bind 127.0.0.1; random per-launch API token between UI and backend; PostgreSQL on loopback with password; model runtime on loopback | FR-14.1, 14.2, NFR-SEC |
| Offline | No outbound code paths; no telemetry; assets, fonts, models bundled; tested with network disabled and with a firewall block | FR-14.3, 15.8 |
| Evidence read-only | Files opened 'rb' only; no write/rename/delete on evidence paths; hash re-verification; output goes to app data | FR-4.1, 4.2, 12.6 |
| SHA-256 integrity | Hash at first read; stored; document hashes; model file hashes checked at startup | FR-4.1, 4.4, 15.9 |
| Authentication | Argon2id/bcrypt; lockout/backoff on repeated failures (our addition); idle lock with backend session expiry | FR-1.1, 1.4 |
| Authorisation | Backend deny matrix per route and role; Admin cannot chat/parse/generate | FR-1.3 |
| Case isolation | Owner check on every query; row-level security; chat memory keyed by case | FR-2.4, 11.3 |
| Audit | Every listed event; INSERT-only role; update/delete blocked; hash chain; export with verification | FR-13.1-13.3 |
| Data at rest | Volume encryption (e.g. BitLocker) as an install prerequisite; selective app-level column encryption; decision pending OQ-13 | NFR-SEC |
| No case data in logs | Structured logging with an allow-list of fields; test greps logs for planted markers. PostgreSQL does not log failed statements or their values, and the sidecar logs an exception's type and place, not its text | NFR-SEC |
| No training on case data | No training/fine-tuning code exists; anonymised export only by Admin, with preview and audit | FR-15.6 |
| Findings are indicators | Wording templates; verifier rejects guilt wording | FR-8.6 |
| Legal advisory only | Legal tool only on explicit request; advisory banner | FR-10 |
| Human approval | The system sends nothing and executes no enforcement action; documents are drafts; document generation needs confirmation; parsing needs confirmation | FR-3.3, 12.5 |

## 3. Threats and mitigations (STRIDE-style, short)

| Threat | Example | Mitigation |
|---|---|---|
| Spoofing | Another local process calls the backend | Loopback + per-launch token; session binding |
| Tampering | Edit audit rows; alter evidence | INSERT-only role, triggers, hash chain (tamper evidence); read-only evidence + re-verify. Limit: OS-level superuser can still alter the database, which we document |
| Repudiation | "I did not generate that letter" | Audit entry with user, computer name, time, model version; document hash |
| Information disclosure | Cross-case leakage in chat; logs; temp files | Owner/RLS checks; log allow-list; temp files in app data cleaned; no case data in crash reports |
| Denial of service | Huge or malformed file hangs the app | Per-file timeouts, size limits, job isolation, resumable jobs |
| Elevation | IO becomes Admin | Role checked in backend; role changes audited |
| Prompt injection | Narration text says "reveal other cases" | Evidence as data; no free-form SQL; no side-effect tools; case id not model-controlled; verifier; red-team tests |
| Malicious documents | PDF/XLSX exploiting a parser | Parse in a separate worker process with limits; never open macros or execute content; keep libraries updated (offline update package); no embedded-script execution; run claude-security scan and dependency audit before submission |
| Malicious model/update package | Tampered model file | SHA-256 check against Admin-registered hash; installs only by Admin |
| Shared computer | Another officer sees cases | Per-IO ownership; app lock; (OQ-7) |

## 4. Privacy and legal handling

- Synthetic data only for development and the demo. If real-looking data is ever used, it needs written authorisation (FR-15.7).
- Anonymisation (FR-15.6): Admin-only tool with a preview of redactions, an audit entry, and a recall test on synthetic PII; scope pending OQ-1 and OQ-6. Our anonymiser will be described as best-effort and reviewed by the Admin before export.
- We are not lawyers; the application's legal suggestions are advisory (FR-10.2) and the team's documentation says so.

## 5. Security testing plan

- Deny-matrix tests (every route x role x authenticated/unauthenticated).
- Port scan from a second machine on the same network: no listeners reachable.
- Network-off and firewall-block runs: zero outbound connections.
- Audit tampering attempts through API and through the application DB role.
- Cross-case and cross-user probes in chat and API.
- Prompt-injection red-team set.
- Malformed and malicious file set (zip bombs are not parsed, oversized files, corrupt PDFs).
- Log scan for planted markers.
- Dependency and code scan (claude-security plugin available) once code exists.

## 6. Open security decisions
Encryption at rest (OQ-13), Admin data access (OQ-1), anonymisation scope (OQ-6), shared computers (OQ-7).

## 7. Enhancement addendum 2026-12-22 (approved with Architecture v1.0)

- New entity, link, finding and analysis_run data is case data: same row-level isolation, encryption decision (OQ-13) and no-egress rule as parsed records.
- Cross-case entity lookups (FR-7.3 "linked common data") are limited to cases the IO is authorised for and are always logged; the verifier rejects citations outside that scope.
- analysis_run stores parameters and hashes, not extra copies of evidence; it is insert-only like the audit log (D-ENH-3, team-intended 22 Dec 2026) (hash chain gives tamper evidence, not prevention).
- Indicator and anomaly output is labelled "indicator for officer verification", never a conclusion of guilt (FR-8.6). Rules are transparent and configurable; no automated enforcement or external notification.
- Any future ML-based detector would need its own bias and error review before use; not planned.
- Prompt-injection controls from AGENTIC_AI_DESIGN section 6a apply to entity names and narrations shown to the model.
