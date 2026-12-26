# PRODUCT_FEATURE_COMPARISON_MATRIX

Companion to EXISTING_SOLUTIONS_DETAILED_COMPARISON.md (sources and URLs are there). All entries valid as of **22 Dec 2026**, from public vendor/project pages read through a summarising fetch tool.

## Legend

| Code | Meaning |
|---|---|
| **C** | Confirmed: stated on a page we read |
| **P** | Partially supported: related capability is stated, but not the full row as defined (reason in notes) |
| **NV** | Not verified: **not stated on the pages we read, which does NOT mean the product lacks it** |
| **NA** | Not applicable: outside the product's purpose by design |

Our own column shows what the **PDF requires or we plan**. It is a plan, not a tested result. No claim of superiority is made.

## Matrix

Columns: AX = Magnet AXIOM, EN = EnCase Forensic, CD = CDAMS, i2 = i2 Analyst's Notebook, FT = Exterro FTK, WI = Wipro WINGS AML, IN = Innefu IntelELinx, CT = C-trace, AU = Autopsy, TS = Timesketch.

| Feature | AX | EN | CD | i2 | FT | WI | IN | CT | AU | TS | Our plan (PDF ref / ENH) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Case management | C | P | NV | P | P | P | NV | C | NV | P | Mandatory FR-2.x |
| Evidence ingestion (files, images, structured data) | C | C | NV | P | C | P | C | P | C | NV | Mandatory FR-3.x, FR-5.x |
| SHA-256 integrity | NV | P | NV | NV | P | NA | NV | NV | P | NV | Mandatory FR-4.1 |
| CDR analysis | NV | NV | NV | P | NV | NA | C | C | NV | NV | Mandatory FR-5.1, FR-8.x |
| IPDR analysis | NV | NV | NV | P | NV | NA | C | NV | NV | NV | Mandatory FR-5.2, FR-8.3 |
| CAF (subscriber form) parsing | NV | NV | NV | NV | NV | NA | NV | NV | NV | NV | Mandatory FR-5.3 |
| Bank statement processing | NV | NV | NV | P | NV | P | NV | NV | NV | NV | Mandatory FR-5.4 |
| Cross-case correlation | P | NV | NV | P | NV | NV | NV | NV | NV | NV | Mandatory FR-7.3 (linked common data), ENH-004 |
| Entity-relationship graphs | C | NV | NV | C | P | NV | C | P | NV | NV | Not required by PDF; ENH-004 (P1) |
| Timeline analysis | C | C | NV | C | C | NV | C | NV | C | C | Not required by PDF; ENH-005 (P1) |
| AI-assisted investigation | P | P | NV | NV | P | C | P | NV | NV | NV | Mandatory FR-7.x, FR-9.x |
| Natural-language queries | NV | NV | NV | NV | P | NV | NV | NV | NV | NV | Mandatory FR-7.1, FR-7.2 |
| Tamil support | NV | NV | NV | NV | NV | NV | NV | NV | NV | NV | Mandatory FR-7.2, FR-15.3, ENH-003 |
| Local AI execution | NV | NV | NV | NV | NV | NV | NV | NV | NV | NV | Mandatory FR-14.2 |
| Offline functionality | NV | P | NV | NV | C | NV | NV | NV | NV | NV | Mandatory FR-14.3 |
| Evidence citations (per-answer, row-level) | P | NV | NV | NV | NV | NV | NV | NV | NV | NV | Mandatory FR-7.3, FR-5.5, ENH-001 |
| Audit logging | NV | C | NV | NV | NV | NV | NV | NV | NV | NV | Mandatory FR-13.x |
| Report generation | P | C | NV | P | NV | NV | C | C | C | NV | Mandatory FR-12.x |

## Notes behind each non-obvious cell

- **Case management, EnCase/i2/FTK/WINGS = P**: workflow automation, central data store, portable case or alert investigation is stated; a "case" object was not described in those words.
- **SHA-256, EnCase = P**: hashing for authenticity stated, algorithm not named. **FTK = P**: MD5 and SHA-1 named, SHA-256 not stated. **Autopsy = P**: hash-set filtering (MD5-based formats named); image-integrity verification not stated on the features page.
- **CDR/IPDR/bank, i2 = P**: call records, IP logs and financial transactions are accepted as input; specialised analysis functions for them were not described.
- **Cross-case, AXIOM = P**: Connections link artifacts across sources inside a case; cross-case behaviour not stated.
- **AI-assisted, AXIOM/EnCase = P**: ML tagging or image classification, not an investigator question-answering assistant. **FTK = P**: Exterro Intelligence summaries, semantic search and "Armour" natural-language actions were on one page we read; the other page did not name them. **WINGS = C** for agentic workflows on the bank side. **IntelELinx = P**: title says "AI-Powered", no feature named.
- **Natural-language queries, FTK = P**: "Armour for FTK" (natural language to controlled forensic action) and semantic search, from one vendor page.
- **Offline, FTK = C**: portable case for offline review was stated on both FTK pages; air-gapped Standalone on one. **EnCase = P**: on-prem licensing stated, air-gap not stated.
- **Evidence citations, AXIOM = P**: source linking from artifacts back to File System and Registry is stated, which is a source pointer, not a per-answer citation.
- **Audit logging, EnCase = C**: "All actions are logged" in FAQ wording; log structure and tamper evidence not described.
- **Report generation, AXIOM/i2 = P**: "end of case reporting" mention; redacted chart sharing.
- Several **NV** cells are probably features that exist in some form (for example hashing and audit in AXIOM, CDR in specialised suites). They need a manual, datasheet or trial to settle. We recommend not spending hackathon time on that: our value must not depend on a competitor lacking a feature.

## What the matrix does and does not show

- It shows the **pattern** in public pages: forensic suites emphasise images/artifacts/timelines; telecom tools emphasise CDR and link analysis; bank AML tools emphasise alert triage.
- It does **not** show that any capability is absent anywhere. The three rows where all ten competitor cells are NV (CAF, Tamil, local AI) are research-reach limits, not proof of a gap.
- Our column is requirements and plan only. Nothing is built or tested.
