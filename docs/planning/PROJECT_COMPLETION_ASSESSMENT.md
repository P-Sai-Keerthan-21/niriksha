# Project completion assessment

23 December 2026. Requirement by requirement: `docs/requirements/REQUIREMENT_TRACEABILITY_MATRIX.md`.

| Label | Meaning here |
|---|---|
| IMPLEMENTED | The code exists |
| TESTED | Automated tests cover it with synthetic data |
| VERIFIED | Also tried in the real program or measured |
| UNVERIFIED | Nobody has tried it under real conditions |

## 1. By area

| Area | Labels | Missing or weak |
|---|---|---|
| Login, roles, lock | IMPLEMENTED, TESTED | |
| Cases, folder, scan, hashes | IMPLEMENTED, TESTED | |
| Import of calls | IMPLEMENTED, TESTED | UNVERIFIED with real operator files |
| Import of IPDR, CAF, bank statements | IMPLEMENTED, TESTED | UNVERIFIED with real files; no Tamil forms |
| Searches, profile, timeline, links, leads | IMPLEMENTED, TESTED | Limits are proposals. NEEDS IMPROVEMENT: names match only when written the same way |
| Next steps, case summary | IMPLEMENTED, TESTED | UNVERIFIED by an officer |
| Legal list | PARTIALLY IMPLEMENTED | Not checked by a lawyer; TRAI rules missing |
| Citation check | IMPLEMENTED, TESTED | |
| Assistant | PARTIALLY IMPLEMENTED, TESTED | Payments, sessions, subscribers, leads and links need no model. Questions about calls do; the model in use is a placeholder |
| Model choice and accuracy | BLOCKED | Downloads stopped. NOT MEASURED |
| Tamil | IMPLEMENTED | UNVERIFIED: written by a machine |
| Conversations | IMPLEMENTED, TESTED | A follow-up uses the last search only |
| Documents | IMPLEMENTED, TESTED | Wording and layout are our proposal |
| Audit, anonymised export | IMPLEMENTED, TESTED | What to remove must be confirmed |
| Desktop application | IMPLEMENTED, TESTED, VERIFIED with the real backend | No officer and no screen reader has tried it |
| Package, first start | PARTIALLY IMPLEMENTED | BLOCKED here: Windows refuses the unsigned program. UNVERIFIED on a second computer |
| OCR (optional) | IMPLEMENTED, TESTED, VERIFIED with one invented scan | Printed English and digits only. UNVERIFIED with real scans |

## 2. Known problems

| Problem | Effect | Plan |
|---|---|---|
| No commit exists | Work cannot be restored | Question 13.1 |
| After a forced end of the sidecar, PostgreSQL keeps running | The next start uses it, but nobody stops it | Accept for the prototype |
| An import cannot be cancelled | 100,000 lines take 4 to 14 s; the progress is shown | Accept |
| An interrupted import starts again from the beginning | No half data, but not "resumable" in the strict sense. Reading a scan does continue at the next page | Ask the organisers if this is enough |

## 3. Dependencies

Backend: `requirements.lock` pins everything. Licences are permissive except fpdf2 and the two psycopg packages (`psycopg`, `psycopg-pool`) (LGPL-3.0, used unchanged) and tqdm (partly MPL-2.0); PyInstaller, used only for building, is GPL-2.0. `opentelemetry-api` comes with FastAPI; without its exporter, which is not installed, it sends nothing. Ollama 0.40.19 must be installed separately, because models are not part of the package.
