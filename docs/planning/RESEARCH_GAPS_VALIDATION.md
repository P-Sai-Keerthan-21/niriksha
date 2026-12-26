# RESEARCH_GAPS_VALIDATION

Status: research enhancement, planning only. Access date **22 Dec 2026**.
An in-project reading by one AI session. It is **not peer review** and not an outside review.

## 1. The hypothesis under test

> "A locally deployed, bilingual Tamil-English investigation assistant that analyses multiple structured forensic evidence sources, executes deterministic analytical tools and provides verifiable source-level citations."

**Verdict (within search reach):** the individual pieces are each supported by prior work or existing products, and we did **not** find a source that combines all of them for CDR + IPDR + CAF + bank statements. That is a statement about what our searches reached, not proof that none exists. We make **no novelty or "first" claim**. The defensible framing for the hackathon is **"an integration and verification-quality contribution for the PS1 workflow"**, not a research breakthrough.

## 2. Research log (what was searched, opened, blocked)

| Query / target | Date | Opened | Blocked / not opened | Stopped | Conclusion (within what was opened) |
|---|---|---|---|---|---|
| Six products (official pages) | 2026-12-22 | AXIOM, EnCase, FTK (2 pages), i2 (page + infosheet), WINGS, IntelELinx, C-trace, Autopsy features, Timesketch README, AXIOM blog | cdranalyst.in (robots), CDAMS: no source found, Cognyte NEXYTE (blog only earlier), Plaso | no | No verified product combines the target pieces; many cells NV |
| "CDAMS" (2 searches incl. one extended) | 2026-12-22 | GeM tender page | cdranalyst.in | no | Product unidentified; no claim |
| AI digital forensics / LLM reliability | 2026-12-22 | abstracts of 2504.02963, 2409.02572, 2602.20202, 2512.16614, 2402.02452, 2402.13746 | full texts not read | yes (abstract-level) | Problem recognised in literature; solutions at proof-of-concept level |
| Citation grounding | 2026-12-22 | abstract 2305.14627 (ALCE) | full text | yes | Citation support is imperfect even for strong models (general QA, not forensics) |
| CDR/IPDR analytics | 2026-12-22 | abstracts 1809.09747, 1404.1295 | other hits unopened (Neo4j blog, 2511.12387, others) | yes | Network analytics on call records is established (2014, 2018); not LLM-based |
| AML/financial | 2026-12-22 | abstract 2405.19383 | 2503.10058, 2609.37155 unopened | yes | Network analytics for AML surveyed (97 papers); synthetic-data optimism warned |
| Tamil LLMs | 2026-12-22 | abstracts 2311.05845 (Tamil-Llama), 2610.18420 (Agaram 2.5B), 2501.15747 (IndicMMLU-Pro) | MILU 2411.02538 Tamil inclusion unconfirmed; BHASA 2309.06085 unopened | yes | Tamil models exist; tool-calling and factual reliability reported weak or limited by the authors |

Search tools: WebSearch, WebFetch only (connectors dropped on user instruction "Continue without this connector"; one earlier Context7 call for Ollama docs is disclosed in EXISTING_SOLUTIONS_AND_RESEARCH.md).

## 3. Evidence by research area

Access label key: `abstract-only`, `page-summary`, `search-summary`. **No paper below was read in full.**

| Area | Source | Access | What it supports | What it does not show |
|---|---|---|---|---|
| AI in digital forensics (survey) | "Digital Forensics in the Age of Large Language Models", arXiv:2504.02963 | abstract-only | LLMs are being studied for DF tasks; accuracy and reliability concerns recur | Nothing about CDR/IPDR/bank or Tamil |
| LLM-assisted DFIR | GenDFIR, arXiv:2409.02572 | abstract-only | Framework for LLM-assisted incident reporting | Local deployment or citations not confirmed |
| Evidence-grounded generation | Gao et al., ALCE, arXiv:2305.14627 (EMNLP 2023) | abstract-only | Even the best models lack complete citation support about 50% of the time on ELI5 (authors' number, general QA) | Forensic data; structured tables; our verifier's effect |
| LLM + knowledge graph for forensic reliability | Khatiwala, Addai, Xu, arXiv:2602.20202 (COMPSAC 2025 DOI in abstract) | abstract-only | LLM output tied to a Digital Forensic Knowledge Graph with deterministic UIDs; authors claim >95% extraction accuracy on a 13 GB image, 61 apps | Independent replication; applicability to telecom/bank data; the figure is an **author claim** |
| Uncertainty / escalation | Boato et al., "Don't Guess, Escalate", arXiv:2512.16614 | abstract-only | Position paper arguing forensic AI agents should abstain/escalate when uncertain | **No experiments** per the abstract; a vision, not evidence of effectiveness |
| XAI in cyber forensics | Alam & Altiparmak, XAI-CF, arXiv:2402.02452 | abstract-only | XAI called indispensable and still in infancy (survey 2014-2023) | Specific methods for our case |
| Forensic knowledge graphs | Alshumrani et al., arXiv:2402.13746 | abstract-only | Unified graph for heterogeneous digital evidence, case study | Detail beyond abstract |
| CDR/IPDR analytics | Joshi et al., arXiv:1809.09747; Ferrara et al., arXiv:1404.1295 | abstract-only | Network analysis of call records for investigation is established (2014, 2018; Delhi Police anonymised data in the first) | Any LLM or bilingual component |
| Financial network analytics | Deprez et al., arXiv:2405.19383 | abstract-only | Systematic review of 97 papers; caution with GNNs; synthetic data can look overly optimistic | Bank statement parsing for police use |
| Tamil LLM | Tamil-Llama arXiv:2311.05845; Agaram 2.5B arXiv:2610.18420; IndicMMLU-Pro arXiv:2501.15747 | abstract-only | Tamil-capable open models exist; Agaram reports tool-calling choice 25/25 prompts but exact args only 16/25 on its own checkpoint-selection set, knowledge benchmarks near chance, factuality listed as open problem (authors' numbers, own harness) | Performance on **our** telecom/bank/legal Tamil tasks; independent evaluation |
| Human-in-the-loop forensics | 2512.16614, XAI-CF | abstract-only | Supports keeping the IO as decision-maker | A tested HITL design for CDR chat |
| Local LLM deployment | Ollama docs (Context7, earlier), Qwen3-8B and Gemma 3 model cards (earlier) | repository/page | Local runtimes and open models exist with stated licences (Apache 2.0 for Qwen3-8B; Gemma Terms of Use) | Speed on the unknown target hardware (OQ-3) |

## 4. Separating real research limitations from our engineering improvements

| # | Statement | Type | Evidence level |
|---|---|---|---|
| L1 | LLMs can produce unsupported or wrongly cited statements | **Real research limitation** | Literature (ALCE abstract; DF reliability paper abstract); general, not specific to our data |
| L2 | Small Tamil-capable open models have limited factual and tool-use reliability | **Real research limitation** | Agaram authors' own admission; our model bake-off must measure it for our tasks |
| L3 | XAI for forensic AI is immature | **Real research limitation** | XAI-CF survey abstract |
| L4 | Reliable abstention/escalation for forensic agents is argued but unproven | **Real research limitation** | Position paper without experiments |
| E1 | Mechanical check that every cited ID exists and every number matches a tool output | **Our engineering improvement** (a control, not a research result) | Reasoning; to be shown by our tests, not claimed in advance |
| E2 | Restricting the LLM to a fixed set of deterministic tools (no free SQL) | **Our engineering improvement**; same direction as the knowledge-graph/UID idea in 2602.20202 | Reasoning + that paper's abstract |
| E3 | Tamil/English glossary, numeral and transliteration normalisation | **Our engineering improvement** | Reasoning; to be measured on our eval set |
| E4 | Per-answer provenance record (model hash, tool calls, input hashes) | **Our engineering improvement**; aligned with PDF FR-15.9, FR-13.1 | PDF |
| E5 | Rule-based indicators with thresholds and linked rows | **Our engineering improvement**; matches PDF FR-8.6 | PDF |

Rule: E-items are **hypotheses to be tested** by our evaluation (FR-15.11). We do not claim they solve L1-L4, only that they are expected to reduce risk.

## 5. Validated, weakened and withdrawn gap statements

| Gap statement (earlier or proposed) | Status | Reason |
|---|---|---|
| "No tool combines CDR+IPDR+bank+CAF+local LLM+Tamil+citations" | **Weakened** to "none found in the pages and papers we reached" | Page-level reading; CDAMS unidentified; manuals unread |
| "Commercial tools lack AI" | **Withdrawn** | AXIOM, EnCase, FTK, WINGS state AI features |
| "Commercial tools lack natural-language chat" | **Withdrawn** | FTK page states natural-language "Armour" actions and semantic search |
| "Existing tools lack hashing/audit" | **Withdrawn** | Not stated on a page is not absence; EnCase states logging; FTK names MD5/SHA-1 |
| "Tamil investigative LLM assistant is novel" | **Not claimed** | Tamil models exist; we only searched abstracts; we cannot rule out unseen work |
| "Row-level citation verification is novel" | **Not claimed** | Citation generation is a studied topic (ALCE); our control is an engineering application |
| "Local/offline AI investigation is unique" | **Not claimed** | FTK Standalone offline claims exist; local LLM runtimes are common |
| "PS1 value = a trustworthy, cited, offline workflow for Tamil Nadu officers" | **Retained as a design goal**, matches the PDF's own requirements | Not a novelty claim |

## 6. Honest positioning for the abstract and the jury

Say: "We integrate deterministic analytics, local inference, strict source citation checking and Tamil/English handling for the four evidence types in the problem statement, and we measure how often answers are fully supported by source rows on a synthetic benchmark."

Do not say: "first", "novel", "unique", "state of the art", "outperforms", or any accuracy number before we have measured it on our own held-out data.

## 7. What would strengthen the validation (if time allows, none blocks P0)

1. Read the full text of 2602.20202 and 2512.16614 (closest to our design).
2. Obtain an operator-side brochure or demo of the CDR tool Tamil Nadu Police uses or is procuring (CDAMS or other).
3. Open Plaso and Cognyte NEXYTE pages.
4. Our own measurement: citation precision/recall and fabricated-statement rate on the synthetic set (FR-15.11).
