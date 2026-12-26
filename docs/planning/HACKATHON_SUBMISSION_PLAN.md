# HACKATHON_SUBMISSION_PLAN

## 1. Abstract (due Sun 27 Dec; aim to submit Sat 26 Dec)

Format, length and template are **unknown** (OQ-10): check the registration link https://bit.ly/TNPOLICEHACKATHON2026 before writing. We have not opened that page.

Proposed structure (adapt to the template):
1. Problem and context: officers analyse CDR/IPDR/CAF/bank records manually; need a local, offline, Tamil-capable assistant. Cite the official PS and its constraints.
2. Our approach: one local application; deterministic analysis; model for language; every answer cited; indicators not conclusions.
3. Architecture in one diagram (from SYSTEM_ARCHITECTURE).
4. How it meets the mandatory requirements: a one-page mapping table (from the RTM, summarised).
5. What is distinctive (only claims we can back): row-level citation with a verifier; deterministic calculations; Tamil/English/mixed evaluation harness; offline packaging. No "first" or "novel" claims unless the pre-abstract search supports them.
6. Evaluation plan: the metrics in DATASET_AND_TESTING_STRATEGY; synthetic data only.
7. Plan and team: the five-week roadmap.
8. Limitations and responsible use: indicators for verification; advisory legal output; no autonomous actions; no case data leaves the machine.

Do not include results we do not have. Include a clearly labelled mock UI screenshot only if labelled "mock-up".

## 2. Final deliverables (14)

| # | Deliverable | Owner (assign) | Due |
|---|---|---|---|
| 1 | Abstract | | 26 Dec |
| 2 | Project requirements document (this charter + RTM) | | done in draft 22 Dec |
| 3 | Architecture documentation | | 27 Dec draft, final 25 Jan |
| 4 | Database design | | 25 Jan |
| 5 | Working prototype | | 10 Jan (functioning slice), 21 Jan (complete) |
| 6 | Complete source code | | 26 Jan freeze |
| 7 | Synthetic test datasets + generator | | 12 Jan |
| 8 | Test reports (unit, integration, security, performance, AI-eval) | | 27 Jan |
| 9 | Security documentation | | 25 Jan |
| 10 | User documentation (Tamil and English quick guide) | | 26 Jan |
| 11 | Technical documentation incl. model card (FR-15.10) | | 26 Jan |
| 12 | Demonstration script | | 25 Jan |
| 13 | Final PowerPoint presentation | | 27 Jan |
| 14 | GitHub repository (we will ask before creating one) | | 28 Dec |

## 3. Final presentation outline

Problem statement; the existing problem; proposed solution; what is distinctive; architecture; technology stack; live demonstration; testing and results (real numbers only, failures included); real-world applicability (what a deployment would still need); future scope. Only describe features that were demonstrated working. Assignment of the PPT tool (PowerPoint file or a slide artifact) after the format is known.

## 4. Demonstration script
Use PROTOTYPE_PLAN section 3, extended with: document generation in Tamil, audit viewer/export, anonymised export preview (if OQ-1 is clarified), network-off proof. Have a recorded backup video of a successful run (made from a real run, labelled as a recording).

## 5. Standing out (honestly)
- Show the verifier rejecting a deliberately wrong answer.
- Show Tamil results with real evaluation numbers, including weaknesses.
- Show the audit chain detecting a tampered entry.
- Show the evidence folder hash unchanged after the whole workflow.
- Offline demo with the network visibly disabled.

## 6. Risks to submission
Unknown judging criteria (OQ-11); demo machine differences; Tamil quality; overclaiming. Mitigation: rehearse on the demo machine; keep claims within measured results.
