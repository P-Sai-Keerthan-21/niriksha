# PROJECT_CHARTER

Status: **ARCHITECTURE v1.0 FORMALLY APPROVED on 22 Dec 2026** (section 11). Documentation only. No application code has been written. Implementation has NOT started and requires a separate explicit instruction.
Prepared: 22 Dec 2026. Written by an AI session (Claude) with the team's materials; it is not an outside review.

## 1. What we are building (from the official PDF)

An **AI Investigation Chat & CoWork System**: a local desktop application on an investigating officer's computer. The officer links a case folder (CDR, IPDR, CAF, bank statements, other documents), then uses a chat assistant in Tamil or English to analyse the records, get guidance on next steps, and produce reports, letters and email drafts. The AI model runs locally; case data leaves the computer only after an Administrator anonymises it (FR-15.6).

Source of truth: `Agentic AI for Cybercrime Investigation.pdf` (8 pages, read in full). 75 requirements: 71 functional (66 Mandatory, 5 Optional = FR-6.1..6.5 OCR) + 4 non-functional. See REQUIREMENT_TRACEABILITY_MATRIX.md.

## 2. Event facts (given by the team; not independently verified)

| Item | Value |
|---|---|
| Event | TN Police Hackathon 2026, Cyber Crime Wing, Tamil Nadu Police |
| Event date | 29 Jan 2027 (Friday) |
| Abstract deadline | 27 Dec 2026 (Sunday) |
| Prizes | Rs 1,00,000 / 75,000 / 50,000 |
| Our problem statement | PS 1: Agentic AI for Cybercrime Investigation |

Not known: judging criteria and weights, abstract format and length, whether an installer is expected or a demo is enough, team size limits. See OQ-10 to OQ-12.

## 3. Users

- **Investigating Officer (IO)**: creates cases, parses files, chats, generates documents.
- **Administrator**: manages accounts, views/exports the audit log, anonymises case data for the development team, installs model updates. Cannot chat, parse, generate documents, or alter the audit log.

## 4. Scope

In scope: all 66 Mandatory functional requirements and the 4 non-functional ones. Optional OCR (FR-6.x) is Tier C: only if time remains.
Out of scope: any cloud service, any external LLM API, sending email, training on case data, multi-user server deployment, real case data.

Scope tiers (cut line if time runs short):
- **Tier A (must work in the demo):** FR-1, 2, 3, 4, 5.1, 5.5, 5.6, 7, 8.1-8.3, 11, 12 (one report + one letter), 13, 14, 15.4-15.5, 15.9.
- **Tier B (Mandatory, complete before submission):** rest of FR-5, FR-8.4-8.6, FR-9, FR-10, full FR-12, FR-15.x documents/evaluation, NFR.
- **Tier C (Optional):** FR-6 OCR.

## 5. Environment inspection (actual findings, 22 Dec 2026)

Nothing was installed or connected. Findings:

- **Local computer (connected folder):** Windows x64 laptop. Connected folder `TN Hackton - 2026` contains the official PDF and a zip with the three problem-statement PDFs. The home directory list includes `.ollama`, so Ollama has probably been used on this machine (not verified; models not listed). **RAM, CPU and GPU could not be read** (the shell here is a Linux VM, not the host). See OQ-3.
- **Skills/plugins useful for this project (enabled):** research-integrity (used: claim labelling, research log); engineering (architecture, system-design, testing-strategy, documentation); zizi-skills (planning, security-and-hardening, tdd-skill); superpowers (writing-plans, test-driven-development, verification-before-completion); claude-security (code vulnerability scanning once code exists); pdf and docx/pptx skills (reading PDFs, DOCX template tests, final PPT); Playwright plugin (UI tests; Electron support not verified).
- **Connectors connected:** GitHub (useful later for the repo; will ask before creating anything), Hugging Face (public model cards only), Google Drive/Docs/Slides, Canva, Figma, Gamma (presentation only, never case data). Context7 and Firecrawl are connected; per the team's instruction they are not used from this point.
- **Not suitable for case data by design (cloud services):** Supabase, Vercel, Netlify, AWS, Cloudflare, MongoDB Atlas, Databricks. They conflict with FR-14.2/14.3.
- **Not working / irrelevant:** Discord plugin (needs a bot token; retrying), PostHog (needs reconnect). The application must contain no telemetry.
- **Skills loaded this session:** research-integrity only. The others are available but were not needed for planning; we will load them at implementation.

## 6. Rules we hold ourselves to

1. The PDF is the source of truth; no invented requirements.
2. Case data stays local. No external LLM API. Test data is synthetic or lawfully obtained.
3. Findings are indicators for officer verification, never conclusions of guilt (FR-8.6).
4. Nothing is described as tested unless it was tested. Every implementation task carries requirement IDs.
5. Significant architecture changes are approved by the team first.

## 7. Open questions for the organisers or team

| ID | Question | Why it matters |
|---|---|---|
| OQ-1 | FR-1.3 forbids Admin from using chat/parse/generate, yet FR-15.6 has the Admin anonymise case data. What may the Admin see and do with case data? | Defines a narrow Admin export path; wrong guess breaks FR-1.3 or FR-15.6 |
| OQ-2 | In what file format will the officer supply a document template (FR-12.2)? | Our plan assumes DOCX with placeholders and plain text for email |
| OQ-3 | Target OS and minimum hardware of officers' computers? Demo-machine specifications (UNRESOLVED). Development baseline is recorded in section 11 (i7-13650HX, 24 GB RAM, RTX 4060 Laptop 8 GB) and does NOT answer OQ-3. | Decides model size (FR-15.12) |
| OQ-4 | Real sample layouts of CDR/IPDR/CAF/bank files from operators and banks? Rule definitions for call forwarding? | We have only synthetic layouts; parser coverage is otherwise unverified |
| OQ-5 | Numeric meaning of "a few minutes" and "within seconds" (NFR-PERF)? | Our proposed targets: parse 100k rows <= 120 s, structured query <= 3 s |
| OQ-6 | What exactly must anonymisation redact (names, numbers, accounts, IMEI, addresses)? | Defines the FR-15.6 tool and its test |
| OQ-7 | Can several IOs share one computer? Must crime numbers be unique? | Defines "the investigator's cases" for FR-2.4 and case ownership |
| OQ-8 | Does "openly licensed" accept custom licences such as the Gemma Terms of Use or the Llama licence, or only OSI-style licences? | Limits model choice |
| OQ-9 | Which authoritative legal texts (BNS/IPC, IT Act, PMLA, TRAI rules, BSA/BNSS) may we bundle as the offline legal reference? | Model memory is not a reliable legal source |
| OQ-10 | Abstract format, length, template? | Due 27 Dec |
| OQ-11 | Judging criteria and weights? | Drives what we polish |
| OQ-12 | Is an installer expected, or a demo on one machine? | Packaging effort |
| OQ-13 | What does "encrypted at rest where supported" require? | Plan: BitLocker requirement + selective app-level encryption |
| OQ-14 | UI language: Tamil and English labels for all main actions (NFR-USE). Is Tamil input by keyboard only, or also voice? | Voice is not in the PDF; we assume keyboard only |

## 8. Decisions needing team approval (before any coding)

1. Electron + React/TypeScript (Vite) desktop shell, **not Next.js inside Electron** (see SYSTEM_ARCHITECTURE section 2).
2. Python FastAPI backend as a local sidecar bound to 127.0.0.1.
3. PostgreSQL bundled and started by the app (FR-14.1 requires PostgreSQL and no separate server).
4. One tool-calling agent with deterministic tools and a citation verifier; no multi-agent swarm; custom loop instead of LangGraph.
5. Model chosen by a Tamil bake-off in the first week, not by reputation.
6. Scope tiers in section 4.
7. Team size and availability (the roadmap assumes 3 people at about 60% availability; please correct).

## 9. Correction to my earlier assessment

My earlier message in this conversation was written before I could read the PDF. It treated PS 1 as an open research problem and proposed a "TraceProof" verifier concept with a human-approval review UI. The PDF is a concrete product specification with 75 requirements, and parts of that earlier text (Next.js UI, Docker, per-sentence approval UI) do not match it. This planning set replaces it. The verifier idea survives as the citation verifier required by FR-7.3/7.4/15.4.

## 10. Success criteria

- Every Mandatory requirement traced to a module, a test and an acceptance criterion, and demonstrably passing for Tier A/B by 28 Jan.
- A live, offline demo of the full workflow on synthetic data, including Tamil questions.
- A measured evaluation report (FR-15.11) with real numbers, including failures.

## 10. Additions 2026-12-22 (research enhancement)

- **OQ-15**: Source for "CDAMS" (brochure, demo or vendor name) so it can be compared fairly; it could not be identified from public sources on 22 Dec 2026.
- Decisions D-ENH-1 to D-ENH-6 are listed in ARCHITECTURE_CHANGE_PROPOSAL.md sections 7 and 8.
- New documents: EXISTING_SOLUTIONS_DETAILED_COMPARISON, PRODUCT_FEATURE_COMPARISON_MATRIX, RESEARCH_GAPS_VALIDATION, PROPOSED_INNOVATIONS, ARCHITECTURE_CHANGE_PROPOSAL.

## 11. Architecture v1.0 — formal approval record

**Architecture v1.0: FORMALLY APPROVED.** Approval date: **22 Dec 2026 (Asia/Calcutta, approval instruction received 19:23 IST)**.

Approved decisions (all six approved):
- D-ENH-1: ENH-001, ENH-002, ENH-003 are P0. **Approved.**
- D-ENH-2: ENH-004 to ENH-007 are P1, gated by BOTH (a) the 10 January prototype milestone and (b) completion of the agreed P0 acceptance criteria. **Approved.**
- D-ENH-3: `analysis_run` records are insert-only. **Approved.**
- D-ENH-4: entity investigation is table-first. **Approved.**
- D-ENH-5: ENH-008, ENH-009 and ENH-010 are P2 / Future scope (ENH-010 explicitly included). **Approved.**
- D-ENH-6: CDAMS stays "not verified" unless a reliable source is provided. **Approved.**

Development-machine baseline (recorded; not a demo or target-user machine): CPU Intel Core i7-13650HX; RAM 24 GB; GPU NVIDIA RTX 4060 Laptop GPU, 8 GB VRAM.
Demo-machine specifications: **UNRESOLVED** (open question, see below).
OQ-3 (minimum hardware for officers' computers) remains OPEN; the development baseline does not answer it.

Constraints preserved by this approval: 75 official requirements unchanged (66 Mandatory, 5 Optional FR-6.1 to 6.5, 4 NFR); the approved technology architecture is unchanged; no prototype acceptance test has passed yet.

- Stale wording from the 22 Dec intent draft removed on approval; the approved decision list above is authoritative.
- ID correction: the old ENH-007 is split into ENH-007 (analysis-run record, P1) and ENH-010 (replay, P2 / Future scope, under D-ENH-5). See ARCHITECTURE_CHANGE_PROPOSAL.md section 8.
- Official requirements unchanged: 75 = 66 Mandatory + 5 Optional (FR-6.1 to FR-6.5) + 4 NFR.
- The 10-step milestone list in PROTOTYPE_PLAN.md section 2 is the authoritative workflow.
