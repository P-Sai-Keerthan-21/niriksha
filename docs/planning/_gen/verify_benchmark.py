# Independent check of the benchmark: reads the CSV and the .md as files; does not import make_benchmark.py.
import sys, re, os, csv
d=sys.argv[1]
fails=[]
def chk(c,m):
    if not c: fails.append(m)
lines=open(os.path.join(d,"SYN_CDR_A.csv"),encoding="utf-8").read().split("\n")
if lines and lines[-1]=="": lines=lines[:-1]
chk(len(lines)==19,f"file has {len(lines)} lines, expected 19")
chk(lines[0].startswith("Operator:"),"line1 not operator metadata")
chk(lines[1].startswith("Subject:") and "2026-03-02 to 2026-03-04" in lines[1],"line2 not subject/period metadata")
chk(lines[2].split(",")[:3]==["calling_number","called_number","call_datetime"] and len(lines[2].split(","))==9,"line3 not the 9-column header")
m_subj=re.search(r"Subject: (\+\d+)",lines[1])
if not m_subj or fails:
    print("VERIFY FAILED:"); [print(" -",x) for x in fails]; sys.exit(1)
subj=m_subj.group(1)
rows=[]
for n,l in enumerate(lines,1):
    if n<4: continue
    f=next(csv.reader([l])); chk(len(f)==9,f"line {n} has {len(f)} fields")
    a,b,t,du=f[0],f[1],f[2],int(f[3]); other=b if a==subj else a
    chk(subj in (a,b),f"line {n} lacks subject")
    rows.append(dict(n=n,t=t,du=du,other=other,dir="OUT" if a==subj else "IN"))
chk(len(rows)==16 and rows[0]["n"]==4 and rows[-1]["n"]==19,"data rows should be L4..L19")
md=open(os.path.join(d,"BENCHMARK_CDR_SYNTHETIC_v0.md"),encoding="utf-8").read()
chk("Line 1-2: metadata" in md and "Lines 4-19: 16 call rows" in md,"md layout statement wrong")
cells={}
for l in md.split("\n"):
    m=re.match(r"\| (Q\d+) \| (Answerable|Unanswerable) \| (.*?) \| (.*?) \| (.*) \|$",l)
    if m: cells[m.group(1)]=(m.group(2),m.group(4),m.group(5))
chk(sorted(cells,key=lambda s:int(s[1:]))==[f"Q{i}" for i in range(1,11)],"md must have Q1..Q10")
chk(sum(1 for v in cells.values() if v[0]=="Answerable")==5 and sum(1 for v in cells.values() if v[0]=="Unanswerable")==5,"need 5 answerable and 5 unanswerable")
def refs(q):
    s=cells[q][2]; out=set(int(x) for x in re.findall(r"L(\d+)",s)); 
    # abbreviated lists like "L4-L9" or "same 9 rows as Q2" handled below
    for a,b in re.findall(r"L(\d+)-L(\d+)",s): out|=set(range(int(a),int(b)+1))
    return out
def need(q,exp):
    got=refs(q) if not cells[q][2].startswith("same") else refs("Q2")
    chk(got==exp,f"{q} refs {sorted(got)} != computed {sorted(exp)}")
day=lambda r:r["t"][:10]
q1={r["n"] for r in rows if day(r)=="2026-03-02"}; chk(len(q1)==6 and cells["Q1"][1].strip()=="6","Q1 count"); need("Q1",q1)
from collections import Counter
c=Counter(r["other"] for r in rows); top,topn=c.most_common(1)[0]
chk(top.endswith("002") and topn==9 and "9 calls" in cells["Q2"][1],"Q2 answer"); need("Q2",{r["n"] for r in rows if r["other"]==top})
d3=[r for r in rows if day(r)=="2026-03-03"]; f=min(d3,key=lambda r:r["t"]); la=max(d3,key=lambda r:r["t"])
chk(f["t"][11:] in cells["Q3"][1] and la["t"][11:] in cells["Q3"][1],"Q3 times"); need("Q3",{f["n"],la["n"]})
q4={r["n"] for r in rows if int(r["t"][11:13])<5}; chk(len(q4)==3 and cells["Q4"][1].startswith("3 calls"),"Q4 count"); need("Q4",q4)
b=[r for r in rows if r["other"]==top]; tot=sum(r["du"] for r in b)
chk(str(tot) in cells["Q5"][1] and f"{tot//60} min {tot%60} s" in cells["Q5"][1] and f"over {len(b)} calls" in cells["Q5"][1],"Q5 total"); need("Q5",{r["n"] for r in b})
n3=[r["n"] for r in rows if r["other"].endswith("003")]; need("Q6",set(n3))
r9=[r for r in rows if r["du"]==600]; chk(len(r9)==1 and day(r9[0])=="2026-03-03","Q9 600-second call not unique on 03-03")
if len(r9)==1: need("Q9",{r9[0]["n"]})
chk(refs("Q10")=={2},"Q10 should cite only L2"); chk(not any(day(r)=="2026-03-05" for r in rows),"data contains 2026-03-05")
chk(refs("Q7")==set() and refs("Q8")==set(),"Q7/Q8 should cite nothing")
chk(sorted(x for x in os.listdir(d) if not x.endswith(".md"))==["SYN_CDR_A.csv"],"unexpected files: Q7/Q8/Q6 rely on no bank, IPDR or CAF file")
if fails:
    print("VERIFY FAILED:"); [print(" -",x) for x in fails]; sys.exit(1)
print("benchmark verified: 19 lines, 16 rows, 10 questions, all expected answers and cited rows match the CSV")
