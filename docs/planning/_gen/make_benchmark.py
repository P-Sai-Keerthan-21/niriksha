# Data-preparation script for the synthetic benchmark. NOT application code.
# All numbers are fictional (+91 9000000xxx); no real person or operator.
import csv, sys, datetime as dt, collections
SUBJ="+919000000001"
N={"B":"+919000000002","C":"+919000000003","D":"+919000000004","E":"+919000000005","F":"+919000000006"}
# (datetime, direction OUT/IN, other, duration_sec, cell_id)
R=[("2026-03-02 09:10:00","OUT","B",120,1001),("2026-03-02 09:45:00","OUT","C",60,1001),
("2026-03-02 11:20:00","IN","B",300,1002),("2026-03-02 14:05:00","OUT","B",45,1002),
("2026-03-02 18:30:00","IN","D",30,1003),("2026-03-02 23:50:00","OUT","B",200,1003),
("2026-03-03 00:40:00","IN","B",90,1004),("2026-03-03 02:15:00","OUT","E",15,1004),
("2026-03-03 08:00:00","OUT","B",600,1001),("2026-03-03 12:30:00","IN","C",75,1002),
("2026-03-03 16:10:00","OUT","B",20,1002),("2026-03-03 21:45:00","OUT","F",180,1003),
("2026-03-04 01:30:00","IN","B",40,1004),("2026-03-04 10:00:00","OUT","C",25,1001),
("2026-03-04 15:20:00","IN","E",130,1002),("2026-03-04 19:05:00","OUT","B",310,1003)]
TOWER={1001:"SYN-TOWER-NORTH",1002:"SYN-TOWER-CENTRAL",1003:"SYN-TOWER-EAST",1004:"SYN-TOWER-SOUTH"}
FIRST_DATA_LINE=4   # lines 1-2 metadata, line 3 header
rows=[]
for i,(t,d,o,du,c) in enumerate(R):
    a,b=(SUBJ,N[o]) if d=="OUT" else (N[o],SUBJ)
    rows.append(dict(line=FIRST_DATA_LINE+i,calling=a,called=b,dt=t,dur=du,type="Voice-"+d,imei="350000000000001",imsi="404000000000001",cell=c,tower=TOWER[c],other=N[o],dir=d))
out=sys.argv[1]
with open(out+"/SYN_CDR_A.csv","w",newline="",encoding="utf-8") as f:
    f.write("Operator: SYNTHETIC-TEL (fictional)\n")
    f.write(f"Subject: {SUBJ}  Period: 2026-03-02 to 2026-03-04  IST\n")
    w=csv.writer(f); w.writerow(["calling_number","called_number","call_datetime","duration_sec","call_type","imei","imsi","cell_id","tower_location"])
    for r in rows: w.writerow([r["calling"],r["called"],r["dt"],r["dur"],r["type"],r["imei"],r["imsi"],r["cell"],r["tower"]])
ref=lambda rs:", ".join(f"SYN_CDR_A.csv:L{r['line']}" for r in rs)
day=lambda r:r["dt"][:10]
# ---- computed answers ----
q1=[r for r in rows if day(r)=="2026-03-02"]
cnt=collections.Counter(r["other"] for r in rows); top,topn=cnt.most_common(1)[0]
d3=[r for r in rows if day(r)=="2026-03-03"]; first,last=min(d3,key=lambda r:r["dt"]),max(d3,key=lambda r:r["dt"])
q4=[r for r in rows if 0<=int(r["dt"][11:13])<5]
q5=[r for r in rows if r["other"]==N["B"]]; q5d=sum(r["dur"] for r in q5)
# ---- independent hand-stated expectations (must equal computed) ----
assert len(q1)==6 and [r["line"] for r in q1]==[4,5,6,7,8,9]
assert top==N["B"] and topn==9
assert first["line"]==10 and last["line"]==15 and (first["dt"][11:],last["dt"][11:])==("00:40:00","21:45:00")
assert [r["line"] for r in q4]==[10,11,16]
assert len(q5)==9 and q5d==1725 and [r["line"] for r in q5]==[4,6,7,9,10,12,14,16,19]
assert len(rows)==16 and rows[-1]["line"]==19
print("benchmark checks passed; rows",len(rows))
