import sys, re
sys.path.insert(0, __import__('os').path.dirname(__file__))
from rtm_data import R
from enh_data import E
ids=[r[0] for r in R]
assert len(ids)==len(set(ids)), "duplicate ids"
# expected FR ids from the official PDF (section: count)
counts={1:4,2:4,3:5,4:4,5:6,6:5,7:5,8:6,9:3,10:2,11:3,12:6,13:3,14:3,15:12}
exp=[f"FR-{s}.{i}" for s,c in counts.items() for i in range(1,c+1)]+["NFR-PERF","NFR-REL","NFR-USE","NFR-SEC"]
missing=[e for e in exp if e not in ids]; extra=[i for i in ids if i not in exp]
assert not missing and not extra, (missing, extra)
for r in R: assert len(r)==9, r[0]
mand=sum(1 for r in R if r[0].startswith("FR") and r[5]=="Mandatory")
opt=sum(1 for r in R if r[0].startswith("FR") and r[5]=="Optional")
nfr=sum(1 for r in R if r[0].startswith("NFR"))
assert (mand,opt,nfr)==(66,5,4),(mand,opt,nfr)
def esc(s): return s.replace("|","\\|")
out=["# REQUIREMENT_TRACEABILITY_MATRIX","",
"Source of truth: `Agentic AI for Cybercrime Investigation.pdf` (8 pages, read in full). IDs are the PDF's own. Section 16 has no IDs in the PDF, so NFR-PERF/REL/USE/SEC are our labels.","",
f"Totals (checked by script): **{mand+opt} functional requirements = {mand} Mandatory + {opt} Optional (all Optional ones are FR-6.1 to FR-6.5), plus {nfr} non-functional requirements.** All {len(R)} rows below.","",
"Module key: M1 App & Security, M2 Case & Evidence, M3 Doc Processing, M4 Intelligence & Correlation, M5 Agentic AI, M6 Reporting, M7 Audit & Admin.",
"Test key: UT unit, IT integration, E2E end-to-end, SEC security, PERF performance, AI-EVAL model evaluation. OQ-n = open question in PROJECT_CHARTER.md.","",
"| ID | Official requirement (abridged) | Interpretation / notes | Proposed implementation | Module | Priority | Dependencies | Testing method | Acceptance criteria |","|---|---|---|---|---|---|---|---|---|"]
for r in R: out.append("| "+" | ".join(esc(x) for x in r)+" |")

# ---- ENH section (separate from official IDs) ----
import re as _re
eids=[e[0] for e in E]
assert eids==[f"ENH-{i:03d}" for i in range(1,len(E)+1)], eids
for e in E:
    assert len(e)==9, e[0]
    assert e[2] in ("Proposed enhancement","Future scope","Optional"), e[0]
    assert e[3].split()[0] in ("P0","P1","P2"), e[0]
    for m in [x.strip() for x in e[4].split(",")]:
        if _re.fullmatch(r"FR-\d+\.x", m):
            assert any(i.startswith(m[:-1]) for i in ids), (e[0], m)
        else:
            assert m in ids, (e[0], m, "not an official id")
out+=["","## Enhancement items (ENH) - proposed, not official","",
"These rows are **our proposals**. They do not change, replace or renumber any of the 75 official requirements above. Category: Proposed enhancement = needs team approval; Future scope = not in the hackathon build. Priority: P0 mandatory-core hardening, P1 important differentiator (after prototype milestone), P2 optional/future. Mapping column lists the official IDs each item supports. Rationale: PROPOSED_INNOVATIONS.md.","",
"| ENH ID | Title | Category | Priority | Maps to official IDs | Module | Implementation | Testing method | Acceptance criteria |","|---|---|---|---|---|---|---|---|---|"]
for e in E: out.append("| "+" | ".join(esc(x) for x in e)+" |")
out+=["",f"Totals (checked by script): {len(E)} ENH items; official rows unchanged at {len(R)}.","",
"ENH change log (2026-12-22, v1.0 review): (1) The original ENH-007 \"Analysis run record and deterministic replay\" (P1 record / P2 replay UI) was split explicitly: ENH-007 keeps the analysis-run record (P1); the replay half is now ENH-010 (P2, Future scope). No meaning was dropped. (2) ENH-002 is P0 only; its earlier \"P1 (extended)\" part, linking provenance to analysis_run, is now part of ENH-007. (3) ENH-003 is P0; the earlier \"P1 normaliser extras\" are a stretch inside ENH-003 and not a P0 acceptance criterion."]
open(sys.argv[1],"w",encoding="utf-8").write("\n".join(out)+"\n")
print("rows",len(R),"mand",mand,"opt",opt,"nfr",nfr)
