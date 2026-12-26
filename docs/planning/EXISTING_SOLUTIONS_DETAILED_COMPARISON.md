# EXISTING_SOLUTIONS_DETAILED_COMPARISON

Status: research enhancement, planning only. No code written. Access date for all sources: **22 Dec 2026** (the fetch tool returns page summaries; some pages were served as stored copies with an earlier retrieval date, noted per source).

## 0. How to read this document (evidence rules)

- **Confirmed** = the statement appears on the cited official page (read as a tool-generated summary of the page, not the raw HTML).
- **Not stated on page** = the page does not mention it. **This is NOT evidence that the product lacks the capability.** Many products document hashing, audit logs, offline use and report templates in manuals, datasheets or trial builds that we could not open.
- **Not verified** = we found no source either way.
- Vendor marketing numbers (for example "70% faster review") are quoted as vendor claims only and are not used in our design.
- Access label per source: `page-summary` (official page, summarised by fetch tool), `search-summary` (search snippet only), `abstract-only` (papers).

## 1. Summary table

| # | Product | What it is (one line) | Closest to our PS? | Why |
|---|---|---|---|---|
| 1 | Magnet AXIOM | Digital forensics suite (computer/mobile/cloud) | Low-medium | Strong artifact analysis, timeline, connections, ML tagging; no CDR/IPDR/bank features seen |
| 2 | OpenText EnCase Forensic | Digital forensics suite | Low-medium | Strong evidence integrity/reporting; no CDR/IPDR/bank features seen |
| 3 | CDAMS | **Could not be identified** | Unknown | See 4.3; no claims made |
| 4 | i2 Analyst's Notebook | Visual link/temporal/network analysis | Medium (for graph/timeline) | Accepts call records, financial transactions, IP logs as input; not an evidence-chat tool |
| 5 | Exterro FTK | Digital forensics suite | Low-medium | Offline/portable case; AI summaries; no CDR/IPDR/bank features seen |
| 6 | Wipro WINGS Banking AML | Bank-side AML transaction monitoring | Low | Different user (bank compliance), different data (bank's own ledger) |
| + | Innefu IntelELinx | CDR/IPDR analysis for law enforcement | **Highest** | Police CDR/IPDR/link analysis/timeline/reports |
| + | C-trace (CTRACE SOFT SOLUTIONS) | CDR and tower-dump analysis | High | Police CDR analysis, case management, reports |
| + | Cognyte NEXYTE | Law-enforcement analytics (blog only) | Medium (unverified) | Only a blog/summary seen |
| + | Autopsy / Sleuth Kit | Open-source forensics | Low-medium | Timeline, hash lookup, keyword search, reports; open source |
| + | Timesketch | Open-source collaborative timeline analysis | Medium (timeline only) | Timeline + collaboration; Apache-2.0 |

Reading: **no single product we could verify combines** CDR + IPDR + bank statement parsing + local LLM chat with cited answers + Tamil. That statement is limited to what we could read (see RESEARCH_GAPS_VALIDATION.md for the reach and limits of this finding).

## 2. Per-product detail

For each product the fields are: purpose, architecture (public), features, evidence management, CDR/IPDR, financial, AI, offline/local, security/audit, limitations of our research, licence/availability.

### 2.1 Magnet AXIOM (Magnet Forensics)

Sources: https://www.magnetforensics.com/axiom/ (page-summary; note the fetched text described "Magnet Axiom Cyber", so the page may cover a product family); https://magnetforensics.com/blog/using-magnet-axiom-for-your-forensic-analysis (blog dated 19 Dec 2019, modified 9 Sep 2026; page-summary, so details may be older than current releases); Connections launch: police1.com press release of 25 Sep 2017 (search-summary).

| Field | Finding |
|---|---|
| Purpose | Confirmed: evidence recovery, analysis and insight across computer, mobile, cloud, vehicle sources, centralised in one case. |
| Architecture | Confirmed: two stages named in the blog, AXIOM Process (ingest) and AXIOM Examine (review). Deployment details not stated on pages read. |
| Features | Confirmed: artifact-first processing; Dynamic App Finder for unsupported SQLite apps; custom artifacts (Python/XML); Enhanced Timeline; Connections (visual relationship map by an examiner-chosen attribute such as filename or hash); advanced filtering (proximity, regex); SQLite viewer with custom SQL; World Map view; conversation view; Officer Wellness tools. |
| Evidence management | Confirmed: single case holding many sources. Hash values appear as a Connections attribute and in Project VIC/CAID hash sets. Integrity verification process: **not stated on pages read** (not evidence of absence). |
| CDR/IPDR | Not stated on pages read. |
| Financial | Not stated on pages read. |
| AI | Confirmed: "Magnet.AI" machine-learning models that tag chats and pictures of interest (e.g. vehicles, weapons, documents); examiner chooses which models run. Product page also says "AI-powered analysis". No natural-language question answering with citations seen. |
| Offline/local | Not stated on pages read. |
| Security/audit | Not stated on pages read. |
| Licence | Commercial; free trial offered; Griffeye Advanced included with Premier licence (page statement). Pricing not stated. |
| Tamil | Not verified. |

### 2.2 OpenText EnCase Forensic

Source: https://opentext.com/products/encase-forensic (page-summary, accessed 22 Dec 2026).

| Field | Finding |
|---|---|
| Purpose | Confirmed: "Gather digital forensic evidence reliably, defensibly, and efficiently". |
| Architecture | On-premises delivery (USB, network or electronic licence). The page is inconsistent about "off cloud"/"private cloud" wording, so we treat cloud options as unclear. |
| Features | Confirmed: artifact-first workflow; 36,000+ device profiles; AI-powered image classification (weapons/CSAM); customisable report templates; "court-admissible evidence format"; encrypted file-system acquisition (BitLocker/FileVault); workflow and review automation; volume shadow copy analysis; timeline view; OCR; AFF4. |
| Evidence management | Confirmed: E01/L01 formats named in FAQ; hashing used for authenticity (algorithm not named on page); "All actions are logged" for chain of custody. |
| CDR/IPDR | Not stated on page. |
| Financial | Not stated on page. |
| AI | Confirmed: image classification. NL chat: not stated. |
| Offline/local | On-prem licensing stated; air-gapped operation not explicitly stated. |
| Security/audit | Confirmed: action logging for chain of custody (FAQ wording). |
| Licence | Commercial, one-year term licence (page). |
| Tamil | Not verified. |

### 2.3 CDAMS (Call Data Analysis and Management System)

**Not identified.** Two searches (one extended) on 22 Dec 2026 found no source that names a product "CDAMS". A Tamil Nadu Police GeM tender (Cyber Crime Wing, "Software Based Solution For Mobile Devices And CDR Analysis", bid published 03-Dec-2025, end 23-Dec-2025; https://tenderdekho.com/tender-detail/td-2Y2pVoIJXY, search/page-summary) does not mention CDAMS. `cdranalyst.in/tamilnadu.html` could not be fetched (robots/blocked).

We therefore record every field as **Not verified** and make **no claim** about CDAMS. Action for the team: supply a brochure, demo or the name of the vendor so we can compare it fairly (OQ-15, new).

Useful side finding: Tamil Nadu Police is procuring a CDR-analysis tool as of Dec 2025 (tender title above). This suggests CDR analysis is already a procured capability, so our differentiation should not rest on "CDR parsing exists", but on the cross-source, cited, local, bilingual layer. This is an inference from one tender title, not a verified fact about their tooling.

### 2.4 i2 Analyst's Notebook

Sources: https://i2group.com/i2-analysts-notebook (page-summary); i2 infosheet PDF https://i2group.com/hubfs/i2_Infosheets_Analysts%20Notebook_A4_4pp_Digital.pdf (page-summary).

| Field | Finding |
|---|---|
| Purpose | Confirmed: visual analysis for fraud/crime investigations. |
| Architecture | Confirmed names: Analysis Hub (centralised data store), Analysis Studio (web client), i2 Analyze, i2 iBase. Whether on-prem or cloud: not stated. Desktop product implied. |
| Features | Confirmed: entities/links/events; link analysis; association charts; temporal analysis; social network analysis (intermediaries, hierarchy); spatial views and Esri connector; redacted chart versions for different clearances; drag-and-drop and wizard import. |
| CDR/IPDR/financial | Confirmed: accepts call records, financial transactions, IP logs, mobile forensics data as **input**. Specialised CDR or financial analysis functions: not described. |
| Evidence management | SHA-256/integrity: not stated. |
| AI | Not stated on pages read (a "Responsible AI" nav link exists). |
| Security/audit | Redaction confirmed; audit logging and access control: not stated. |
| Licence | Plans Core/Collaborate/Connect/Pro (subscription) on page; terms not shown. i2 Chart Reader freely available to non-users. |
| Tamil | Not verified. |

### 2.5 Exterro FTK

Sources: https://www.exterro.com/digital-forensics-software/ftk-forensic-toolkit and https://www.exterro.com/forensic-toolkit (both page-summary; one was a stored copy of unknown retrieval date).

| Field | Finding |
|---|---|
| Purpose | Confirmed: deep evidence analysis, "repeatable, defensible" workflows. |
| Architecture | Confirmed: FTK Standalone; FTK Enterprise/Central/Connect with remote collection via agent. |
| Features | Confirmed: distributed processing; full-text indexing; timeline and visualisation; portable case for offline review; chat-thread summarisation; semantic search; facial/object recognition and image grading. Known-file filtering and dedicated reporting: not stated on the second page (the first page's report features were not retrievable). |
| Evidence management | Confirmed: full-disk image hash verification, MD5 and SHA-1 named; formats include native mobile extractions (.UFD, .UFDR) from Cellebrite, GrayKey, XRY, Oxygen. SHA-256: not stated. |
| CDR/IPDR/financial | Not stated. |
| AI | Confirmed: "Exterro Intelligence" summaries and semantic search (first page; the second page did not name it), "Armour for FTK" natural-language to controlled actions (first page). Vendor claims of review-time reduction are not used. |
| Offline/local | First page: FTK Standalone can run in air-gapped environments (the second page did not mention air-gapped use; the two pages are not contradictory, but we only trust "portable case for offline review" as confirmed twice). |
| Security/audit | "Defensible workflows"/chain-of-custody wording; detailed audit log features: not stated. |
| Licence | Free 30-day full trial; terms not stated. |
| Tamil | Not verified. |

### 2.6 Wipro WINGS Banking for AML transaction monitoring

Source: https://www.wipro.com/business-process/offerings/wings-banking-for-aml-transaction-monitoring/ (page-summary).

Confirmed: "AI-powered transaction monitoring"; alert investigation; nine named agents (e.g. Adverse Media Screening, SAR History Review, Case Summarization, Case Ingestion) with "agentic AI-led workflows and human-in-the-loop governance"; listed under Business Process Services. Marketing numbers (60% faster, 40% better detection, 50% lower cost) are unsourced vendor claims and are **not used**. Deployment, local install, offline, audit specifics: not stated.

Relevance: a **bank-side** compliance product working on the bank's own data. It is useful as a reference for "agentic workflow with human-in-the-loop governance" vocabulary, not as a competitor for a police investigator desktop tool that reads bank statements supplied by banks. Different user, data and trust boundary.

### 2.7 Additional commercial CDR/IPDR tools (closest category)

**Innefu IntelELinx**: https://innefu.com/products/intelelinx/ (page-summary). Confirmed: CDR/IPDR analysis platform for law enforcement; imports Excel/TXT/CSV with preset formats; one-click reports; visual link analysis; timelines, geospatial, profiling; "AI-Powered" in the title with no named AI feature on the page; client-server architecture mentioned. Not stated: bank-statement analysis, air-gapped deployment, language support, evidence hashing.

**C-trace (CTRACE SOFT SOLUTIONS PRIVATE LIMITED)**: https://www.cdrsoftwares.com/ (page-summary, stored copy 22 Dec 2026). Confirmed: CDR and tower-dump analysis; dashboard and filters; custom reports; case management; auxiliary lookups (cell ID, azimuth maps, IP lookup). Not stated: IPDR, bank analysis, link analysis (only "connections"), deployment, AI features beyond "intelligent algorithms"/"rule-based algorithms", language support, pricing.

**Cognyte NEXYTE**: seen only in a blog/search summary in the earlier research round; not read in depth. Treated as **Not verified**.

### 2.8 Open-source tools

**Autopsy / The Sleuth Kit**: https://sleuthkit.org/autopsy/features.php (page-summary, stored copy 22 Dec 2026). Confirmed: timeline view; hash-set filtering (NSRL known-good, custom known-bad in HashKeeper, md5sum, EnCase formats); keyword and regex search with indexed text; disk images (raw/dd, E01), local drives, folders; HTML/Excel/Body File reports with extensible reporting modules. Not stated on that page: plugins (the term), CDR, bank data, AI, audit. Licence: page says "open source" and links to a separate licence page (not read).

**Timesketch**: https://github.com/google/timesketch/ (page-summary, stored copy of 24 Sep 2026). Confirmed: collaborative forensic timeline analysis with "sketches", annotations, tags, comments; Apache-2.0; "not an official Google product". Not stated: analyzers detail, formats, AI features.

**Plaso/log2timeline**: not opened; no claim.

## 3. What we learn from them (feeds ENH items)

| Learned from | Practice | How we use it (ENH id in PROPOSED_INNOVATIONS) |
|---|---|---|
| AXIOM Connections, i2 | Visual relationship graph where each edge is explainable by the underlying records | Entity graph where every edge links to source rows (ENH-004) |
| AXIOM/EnCase/FTK/Autopsy/Timesketch | A unified timeline across sources, filterable | Timeline engine with row-level source links (ENH-005) |
| EnCase/FTK | Hash-verified evidence and action logging as chain-of-custody | Already FR-4.x, FR-13.x; add per-answer provenance (ENH-002) and an analysis-run record (ENH-007) |
| FTK | Portable case / offline review | Case export bundle with verification (ENH-008, P2) |
| FTK Armour | Natural-language to **controlled** action | Matches our "NL to deterministic tool call, no free SQL" rule |
| i2 | Redacted charts for different recipients | Redaction option in generated documents (P2, Future scope) |
| IntelELinx / C-trace | Preset import formats per telecom operator, one-click reports | Operator-format profiles and report templates (inside FR-5.x, FR-12.x; not new IDs) |
| Autopsy | Hash-set known-file filtering | Not needed for our evidence types; skip |
| Wipro WINGS | Human-in-the-loop governance language, case summarisation | Already in our design: IO approves every generated document |

## 4. Limits of this comparison

1. Pages were read through a summarising fetch tool; wording may be incomplete. Where a field says "not stated", an operator manual may well document it.
2. Commercial product trials or manuals were not accessed (no install, no sign-up, per team rules).
3. CDAMS unidentified. Cognyte NEXYTE and Plaso not read.
4. Features can change; every row is valid as of 22 Dec 2026 only.
