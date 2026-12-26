import sys,re,glob,os,subprocess
d,pdf,base=sys.argv[1:4]
F=[]
def chk(c,m):
    if not c: F.append(m)
rd=lambda n:open(os.path.join(d,n),encoding="utf-8").read()
rtm=rd("REQUIREMENT_TRACEABILITY_MATRIX.md")
# 1 official requirements vs baseline and vs the PDF text itself
a=open(base,encoding="utf-8").read().rstrip("\n").split("\n"); b=rtm.split("\n")
chk(b[:len(a)]==a,"official RTM section differs from pre-enhancement baseline")
txt=subprocess.run(["pdftotext","-layout",pdf,"-"],capture_output=True,text=True).stdout
pdf_ids=set(re.findall(r"FR-\d+\.\d+",txt))
rows=re.findall(r"^\| ((?:FR-\d+\.\d+)|(?:NFR-[A-Z]+)) \| .*? \| (Mandatory|Optional) \|",rtm,re.M)
fr={i for i,_ in rows if i.startswith("FR")}
chk(len(pdf_ids)==71 and pdf_ids==fr,"FR ids differ from PDF")
chk(len(rows)==75 and sum(1 for i,p in rows if i.startswith("FR") and p=="Mandatory")==66 and sum(1 for i,p in rows if p=="Optional")==5 and sum(1 for i,_ in rows if i.startswith("NFR"))==4,"counts not 66/5/4")
chk(sorted(i for i,p in rows if p=="Optional")==[f"FR-6.{k}" for k in range(1,6)],"optional set is not FR-6.1..6.5")
# 2 ENH table and references
enh={m[0]:m[1] for m in re.findall(r"^\| (ENH-\d{3}) \| .*? \| (?:Proposed enhancement|Future scope|Optional) \| (P\d[^|]*?) \|",rtm,re.M)}
chk(sorted(enh)==[f"ENH-{i:03d}" for i in range(1,11)],f"RTM ENH ids {sorted(enh)}")
want={"ENH-001":"P0","ENH-002":"P0","ENH-003":"P0","ENH-004":"P1","ENH-005":"P1","ENH-006":"P1","ENH-007":"P1","ENH-008":"P2","ENH-009":"P2","ENH-010":"P2"}
for k,v in want.items(): chk(enh.get(k,"").strip()==v,f"RTM priority {k}={enh.get(k)!r}, expected {v}")
docs=[os.path.basename(p) for p in glob.glob(os.path.join(d,"*.md"))]
for n in docs:
    for m in set(re.findall(r"ENH-\d{3}",rd(n))): chk(m in want,f"{n} cites unknown {m}")
    for m in set(re.findall(r"\b(FR-\d+\.\d+|NFR-[A-Z]+)\b",rd(n))): chk(m in fr or m.startswith("NFR-"),f"{n} cites unknown {m}")
# 3 innovation catalogue priorities equal RTM
pi=rd("PROPOSED_INNOVATIONS.md")
cat=re.findall(r"^\| (ENH-\d{3}) \| .*? \| (?:Proposed enhancement[^|]*|Future scope) \| \*\*(P\d)\*\*[^|]*\|",pi,re.M)
chk(len(cat)==10 and all(want[k]==v for k,v in cat),f"PROPOSED_INNOVATIONS catalogue priorities {cat}")
# 4 stale phrases must be gone
stale=["P1 (record)","P1 (extended)","P0-lite","P1 normaliser extras","| P1 / P2 |","ENH-008/009 are Future scope","P0** (minimal)","its analysis_run ids"]
for n in docs:
    t=rd(n)
    if n in ("REQUIREMENT_TRACEABILITY_MATRIX.md",): t=re.sub(r"ENH change log.*","",t)   # the change log quotes the old wording on purpose
    for s in stale: chk(s not in t,f"{n} still has stale phrase {s!r}")
# replay must not be owned by ENH-007
for n in docs:
    for i,l in enumerate(rd(n).split("\n"),1):
        if "replay" in l.lower() and "ENH-007" in l and "ENH-010" not in l and "split" not in l.lower() and "original" not in l.lower():
            chk(False,f"{n}:{i} replay tied to ENH-007 without ENH-010")
# 5 decisions present in charter and proposal
for n in ("PROJECT_CHARTER.md","ARCHITECTURE_CHANGE_PROPOSAL.md"):
    t=rd(n)
    for k in range(1,7): chk(f"D-ENH-{k}" in t,f"{n} lacks D-ENH-{k}")
    if n=="PROJECT_CHARTER.md" or n=="ARCHITECTURE_CHANGE_PROPOSAL.md":
        st=[l for l in t.split("\n") if l.startswith("Status:") or l.startswith("Status: **")]
        chk(bool(st) and "FORMALLY APPROVED" in st[0].upper() and "NOT YET DECLARED" not in st[0].upper() and "NOT DECLARED" not in st[0].upper() and "NOT APPROVED" not in st[0].upper(),f"{n} status line does not record formal approval")
    chk("FORMALLY APPROVED" in t.upper(),f"{n} lacks a formal approval record")
    chk("NOT yet declared" not in t and "not yet formally approved" not in t,f"{n} still states v1.0 is not approved")
# 5b approval consistency: P1 gating must name BOTH conditions wherever it is stated
for n in docs:
    for i,l in enumerate(rd(n).split("\n"),1):
        if re.search(r"P1.{0,80}(after|start|gated|gating)",l) and "ENH-00" in l and "P0" in l:
            chk(("BOTH" in l) or ("both" in l) or ("ENH-00" not in l) or ("prototype" not in l.lower()) , f"{n}:{i} P1 gating does not name both conditions")
# 5b2 exact D-ENH-2 gating wording in the two decision records and in the roadmap
for n,phrase,minc in [("PROJECT_CHARTER.md","gated by BOTH (a) the 10 January prototype milestone and (b) completion of the agreed P0 acceptance criteria",1),("ARCHITECTURE_CHANGE_PROPOSAL.md","gated by BOTH the 10 Jan prototype milestone AND completion of the agreed P0 acceptance criteria",2),("FIVE_WEEK_DEVELOPMENT_ROADMAP.md","starts only when BOTH (a) the 10 Jan milestone is achieved AND (b) the agreed P0 acceptance criteria are complete",1),("PROPOSED_INNOVATIONS.md","start only after BOTH (a) the 10-step prototype milestone",1)]:
    chk(rd(n).count(phrase)>=minc,f"{n} has {rd(n).count(phrase)} of {minc} required two-condition gating statements")
# every decision marked approved, per line
ch=rd("PROJECT_CHARTER.md").split("\n")
for k in range(1,7):
    lines=[l for l in ch if l.startswith(f"- D-ENH-{k}:")]
    chk(len(lines)==1 and "Approved" in lines[0] and "Pending" not in lines[0],f"charter D-ENH-{k} not marked approved")
pr=rd("ARCHITECTURE_CHANGE_PROPOSAL.md").split("\n")
for k in range(1,7):
    rows=[l for l in pr if l.startswith(f"| D-ENH-{k} |")]
    chk(len(rows)>=1 and all("Pending" not in r and "intended" not in r.lower() for r in rows),f"proposal D-ENH-{k} rows not approved: {rows[:1]}")
chk(any("ENH-010" in r for r in pr if r.startswith("| D-ENH-5 |")),"D-ENH-5 row in proposal does not include ENH-010")
chk(any("ENH-010" in l for l in ch if l.startswith("- D-ENH-5:")),"charter D-ENH-5 does not include ENH-010")
# 5c dev baseline recorded identically
base="i7-13650HX"
chk(base in rd("PROJECT_CHARTER.md") and "24 GB" in rd("PROJECT_CHARTER.md") and "RTX 4060" in rd("PROJECT_CHARTER.md"),"dev baseline missing from charter")
# 6 tier leakage: ENH-004..006 must not be called P0
for n in docs:
    for i,l in enumerate(rd(n).split("\n"),1):
        if re.search(r"ENH-00[4-6][^.|;]{0,40}\bP0\b(?! (completion|work|enhancement|items|acceptance))",l):
            chk(False,f"{n}:{i} ENH-004..006 called P0")
# 7 abstract
ab=rd("ABSTRACT_OUTLINE.md")
chk("UNKNOWN" in ab and "OQ-10" in ab,"abstract lacks unknown-format marker")
body=ab.split("Do not include:")[0]
for w in ["first of its kind","novel","unique","state of the art","outperform","real-time","accuracy of","% "]: chk(w not in body.lower(),f"abstract contains {w!r}")
for tag in ["[REQUIREMENT]","[PROPOSED]","[PLANNED]"]: chk(tag in ab,f"abstract lacks {tag}")
if F: print("CONSISTENCY FAILED:"); [print(" -",x) for x in F]; sys.exit(1)
print("consistency OK: 75 official rows (66/5/4) equal the PDF and the baseline; ENH-001..010 consistent across docs; decisions and abstract labels present")
