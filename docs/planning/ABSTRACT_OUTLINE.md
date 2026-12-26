# ABSTRACT_OUTLINE (draft structure only)

**Abstract format and word limit: UNKNOWN (OQ-10).** Check the registration link (https://bit.ly/TNPOLICEHACKATHON2026, not yet opened by us) before writing final text. Do not assume a template.

Labels used below: **[REQUIREMENT]** = stated in the official PS1 PDF (verified against the PDF text); **[PROPOSED]** = our design, not built; **[PLANNED]** = evaluation or work not yet done. **No implementation or evaluation result may be written until it has been measured by us.** The status line (item 9) must be filled truthfully at submission time.

1. **Title (working):** Local, Tamil-English Agentic Investigation Assistant with Verifiable Source Citations for Cybercrime Case Analysis. [PROPOSED]
2. **Problem [REQUIREMENT]:** PS1 asks for a desktop system on the investigating officer's computer that parses CDR, IPDR, CAF and bank statements, answers questions in Tamil, English or mixed language, cites the source of every factual answer, and runs its AI model locally with no external API (FR-5.1 to FR-5.4, FR-7.2, FR-7.3, FR-14.2).
3. **Objective [PROPOSED]:** We aim to build that system with one local language model that chooses deterministic analysis tools, so that counts, matches and indicators are computed by code, not by the model.
4. **Approach [PROPOSED]:** a code-level verifier will check that every cited row exists and every quoted value matches the tool output; if the data does not contain the answer, the system will say so (FR-7.4, FR-15.4 are the requirements this serves; ENH-001 is our proposed hardening).
5. **Integrity and audit [REQUIREMENT, with proposed extension]:** SHA-256 of original files, read-only evidence folder, append-only audit log, model version recorded per session and document (FR-4.1, FR-4.2, FR-13.2, FR-15.9). We propose a per-answer provenance record (ENH-002).
6. **Analysis [REQUIREMENT, with proposed extension]:** profiles, top contacts, call-to-bank matching, night-time and spike patterns, rapid credit-debit sequences, presented as indicators for the officer to verify, not as conclusions (FR-8.1 to FR-8.6). We propose explainable rule output (ENH-006) and a unified timeline (ENH-005) only if time remains.
7. **Privacy and deployment [REQUIREMENT]:** PostgreSQL on the officer's machine, usable offline, no case data sent out, no training on case data (FR-14.1 to FR-14.3, FR-15.6).
8. **Evaluation [PLANNED]:** synthetic data only (FR-15.7). We plan to measure citation precision and recall, fabricated-statement rate, correct refusal when data is absent, and Tamil, English and mixed quality (FR-15.11), starting from the 10-question benchmark in `benchmark/` (not yet run on any model).
9. **Status line (fill truthfully at submission):** "Prototype currently implements: [list of steps actually working]. Evaluation: [measured counts on N synthetic questions] or [planned, not yet run]."
10. **Expected contribution [PROPOSED, hedged]:** we propose an integrated, offline, bilingual workflow with mechanically checked citations for the four PS1 evidence types. We make no claim that this is new compared with other systems; our literature and product search was limited (see RESEARCH_GAPS_VALIDATION.md).

Do not include: "first", "novel", "unique", "state of the art", "outperforms"; speed or accuracy numbers; competitor claims beyond what is verified in EXISTING_SOLUTIONS_DETAILED_COMPARISON.md; features not yet built; ENH-007 to ENH-010 (not needed for an abstract).
