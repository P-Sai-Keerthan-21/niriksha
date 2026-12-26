# RESEARCH_GAPS_AND_NOVELTY

Labels: status = conjectured unless stated. Access labels as in EXISTING_SOLUTIONS_AND_RESEARCH.md. In-project reading, not peer review.

## 1. Candidate gaps (to be confirmed by further search)

```
Claim: Within the sources that loaded, no work was found that combines offline operation, Tamil/English/mixed investigator chat, Indian telecom and bank record parsing, row-level citation and deterministic calculation.
Status: conjectured
Access: reasoning (from a shallow search; see the research log)
Source: none
Not claimed: that no such work exists; that any part is new. Commercial and non-English sources were not searched.
```

Gap G1. **Verifiable local assistant:** every factual statement traces to a source row; every count, total, ranking and date comes from deterministic code, and the model only explains (FR-15.4).
Gap G2. **Tamil/mixed-language reliability evaluation** on investigation-style questions, with refusal and fabrication rates (FR-15.11). Reference 3 suggests Indic performance varies by language and domain, so a measured Tamil result is useful in itself.
Gap G3. **Boundary between deterministic tools and the model**, with an explicit verifier that rejects uncited or unmatched claims.
Gap G4. **Cross-case linkage with citations under case isolation** (FR-2.4 vs FR-11.3).

## 2. What we can honestly say we contribute (draft wording)

1. A design that implements the PDF's behaviour rules at the model-configuration level, not only the UI (FR-15.5), with tests that bypass the UI.
2. A synthetic, ground-truth-labelled dataset and evaluation harness for Tamil/English/mixed investigation questions (FR-15.7, 15.11). Released datasets are our own; we say so.
3. A measured comparison of candidate local models on our harness (numbers only after we run it).

## 3. What we must not claim

- "First", "novel" or "no prior work": not established (research-integrity rule 3).
- "Accurate", "tested", "verified" without measured results from our harness.
- Autonomous identification of suspects. The PDF requires indicators for officer verification (FR-8.6).
- Real-case performance. All our data is synthetic.

## 4. How to turn the gaps into evidence by 28 Jan

| Gap | Evidence we will produce |
|---|---|
| G1 | Citation-validity rate, numeric-match rate on the test set |
| G2 | Per-language answer accuracy, refusal correctness, fabrication rate for 2-3 candidate models |
| G3 | Count of unsupported claims caught by the verifier in red-team tests |
| G4 | Planted-link recall and zero cross-owner leakage |

## 5. Before the abstract (by 26 Dec)

Do the missing searches (research log, "not researched" list) for at least: forensic suites' AI features, LLM-for-CDR/financial-forensics papers, and Tamil LLM evaluations. Then restate gaps within the reach of the searches.

> Update 2026-12-22: this document is superseded in detail by RESEARCH_GAPS_VALIDATION.md and EXISTING_SOLUTIONS_DETAILED_COMPARISON.md. Where they differ, the newer documents govern; gap statements here are treated as hypotheses, not novelty claims.
