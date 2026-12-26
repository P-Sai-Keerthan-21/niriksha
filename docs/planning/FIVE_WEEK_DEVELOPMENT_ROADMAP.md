# FIVE_WEEK_DEVELOPMENT_ROADMAP

Dates: today Tue 22 Dec 2026; abstract due Sun 27 Dec; event Fri 29 Jan 2027 (38 days, 5.4 weeks).
**Assumption (please correct):** a team of 3 working about 60% of the time. Effort is in person-days (pd). If the team is smaller, cut Tier B items from the bottom of each phase. The riskiest unknowns (Tamil model quality, packaging) are tackled first.

| Phase | Dates | Effort |
|---|---|---|
| P1 Research and planning | 22-27 Dec | 6 pd |
| P2 UI/UX and initial prototype | 28 Dec - 3 Jan | 12 pd |
| P3 Core backend and data processing | 4-12 Jan | 18 pd |
| P4 Agentic AI integration | 13-21 Jan | 20 pd |
| P5 Testing, documentation, presentation | 22-28 Jan | 14 pd |
| Buffer/rehearsal | 28 Jan (event 29 Jan) | included |
| Total | | about 70 pd |

## P1 Research and planning (22-27 Dec)
- Tasks: team approves charter decisions; close the research gaps (T-R1 forensic suites' AI features; T-R2 LLM-for-CDR/financial papers; T-R3 Tamil LLM evaluations; T-R4 Gemma/Llama licence text; T-R5 Tesseract Tamil; T-R6 PostgreSQL binaries and Windows packaging; T-R7 PDF library licences; T-R8 Electron security basics); **Tamil model feasibility spike** (run 2-3 candidate models locally on 10 Tamil questions with tool calling; record results honestly); write and submit abstract (see HACKATHON_SUBMISSION_PLAN); send open questions to organisers.
- Dependencies: team availability; demo-machine specification (OQ-3, unresolved). Development baseline recorded: i7-13650HX, 24 GB RAM, RTX 4060 Laptop 8 GB VRAM.
- Deliverables: approved plan; spike notes; abstract submitted by Sat 26 Dec (one day buffer).
- Risks: abstract format unknown (OQ-10); no model passes the Tamil spike.
- Completion: abstract submitted; model shortlist.

## P2 UI/UX and initial prototype (28 Dec - 3 Jan)
- Tasks: repo and CI skeleton; Electron + React shell; FastAPI sidecar; bundled PostgreSQL start/stop; login, roles, idle lock (FR-1); case create/list (FR-2); folder picker, scan, inventory, SHA-256 (FR-3.1-3.3, 4.1-4.2); audit writer (FR-13.1-13.2); bilingual labels; clickable screens for chat and documents (mock).
- Deliverables: **functioning slice of prototype steps 1-6**; packaging spike result (installer or documented setup).
- Risks: Python/PostgreSQL/Electron integration; Tamil UI fonts.
- Completion: steps 1-6 demonstrated on a clean Windows user profile; evidence folder snapshot unchanged.

## P3 Core backend and data processing (4-12 Jan)
- Tasks: synthetic data generator v1; classifier (FR-3.4); CDR parser with metadata-line header detection (FR-5.1); IPDR (5.2); CAF CSV/PDF (5.3); bank CSV/XLSX/PDF (5.4); source links and import summary (5.5, 5.6); resumable jobs; entity index and cross-case links (FR-2.4); analysis tools (FR-8.1-8.5); performance run on 100k rows.
- Deliverables: **first functioning technical prototype: all 10 prototype steps with a simple tool-calling chat (milestone Sun 10 Jan)**.
- Risks: real-world layout variety (OQ-4); PDF bank statements.
- Completion: parser fixture suite green; 100k-row timing recorded (pass or fail).

## P4 Agentic AI integration (13-21 Jan)
- Tasks: final model selection from bake-off; tool catalogue complete; answer schema and verifier; memory and summaries (FR-11); Tamil/mixed handling; follow-ups (7.5); guidance (FR-9); legal lookup on request (FR-10); document generation: templates, missing-field questions, PDF/DOCX/txt, versioning (FR-12, 4.3, 4.4); admin screens: audit viewer/export, model registry, anonymised export (FR-13.3, 15.2, 15.6, 15.9).
- Deliverables: all Tier A and Tier B features working end to end.
- Risks: Tamil quality; verifier too strict or too loose; Tamil rendering in PDF.
- Completion: AI-eval first full run with honest numbers.

## P5 Testing, documentation, presentation (22-28 Jan)
- Tasks: full test passes (unit, integration, E2E, security, performance, offline); fix; AI-eval final run and report (FR-15.11); model card (FR-15.10); security, user and technical documentation; demo script; PPT; rehearsals (at least 3, one with network off); freeze code on 26 Jan; Tier C OCR only if everything else is green.
- Deliverables: items 1-14 in HACKATHON_SUBMISSION_PLAN.
- Risks: late integration bugs; demo-machine differences.
- Completion: three clean rehearsals on the demo machine.

## Cut line
If behind at the end of P3: drop FR-6 (OCR), reduce document variety to one report and one letter, keep all Tier A. If behind at the end of P4: freeze features, spend P5 on tests and the demo.

## Weekly checkpoints
Sun 27 Dec abstract in; Sun 3 Jan steps 1-6; Sun 10 Jan steps 1-10; Thu 21 Jan feature complete; Tue 26 Jan code freeze; Thu 28 Jan final rehearsal.

## Enhancement addendum 2026-12-22 (v1.0 reconciliation; Architecture v1.0 approved 22 Dec 2026)

1. **Naming note.** In this file "P1" to "P5" are **phases**. The enhancement documents use "P0 / P1 / P2" for **priority tiers**. They are unrelated. (The team's reference to "DEVELOPMENT_ROADMAP.md" means this file, `FIVE_WEEK_DEVELOPMENT_ROADMAP.md`.)
2. **Verifier timing contradiction, resolved.** Phase 4 lists "answer schema and verifier", but prototype step 10 (10 Jan, Phase 3) needs a verifier. Resolution: a minimal verifier (ids exist, values match, refusal) is built in Phase 3 for the milestone; hardening (case-scope check, repair attempt, mutation tests, metrics) is Phase 4 (ENH-001).
3. **P0 enhancement placement.** ENH-002: hashes in Phase 2, answer and document provenance in Phase 3 and 4. ENH-003: glossary and normalisers in Phase 3 and 4; the evaluation set starts from the Phase 1 Tamil spike questions and the 10-question benchmark v0. ENH-001: minimal in Phase 3, hardened in Phase 4.
4. **P1 gating (D-ENH-2, approved).** P1 enhancement work starts only when BOTH (a) the 10 Jan milestone is achieved AND (b) the agreed P0 acceptance criteria are complete. The Thu 21 Jan feature-complete checkpoint decides what is kept. Honest expectation: with a team of 3 at 60% (unconfirmed), only part of P1 will fit. Suggested order, cheapest first (recommendation, needs team confirmation): ENH-007 record, ENH-005 timeline, ENH-006 explanation schema (cheaper if the mandatory FR-8.4 and FR-8.5 rules use it from the start), ENH-004 table view (the entity index needed for FR-2.4 is mandatory and is its foundation).
5. **Cut line addition.** If behind at the end of Phase 3: drop all P1 enhancement work, keep P0 enhancements. P2 and Future scope (ENH-008, ENH-009, ENH-010) are never scheduled before everything else is green.
