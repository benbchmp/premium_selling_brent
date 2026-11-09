# Missing rate of delta vs moneyness vols by business days to expiry. Usage: python scripts/diag_sources.py <data_dir>
import csv,sys,collections,bisect
D=sys.argv[1]
v=list(csv.DictReader(open(D+"/vols_1m.csv"))); v2={r["date"]:r for r in csv.DictReader(open(D+"/vols_2m.csv"))}
ex=sorted(r["opt_expiry"] for r in csv.DictReader(open(D+"/expiries.csv")))
dates=[r["date"] for r in v]
def bd(t):
    i=bisect.bisect_right(ex,t); n=ex[i]
    return sum(1 for d in dates if t<d<=n)
m=collections.defaultdict(lambda:collections.Counter())
for r in v:
    if r["date"]>"2026-09-01": break
    k=min(bd(r["date"]),25); m[k]["n"]+=1
    for c in ["1M_ATM50D","30D_100MNY","30D_90MNY"]: m[k][c]+= r[c]==""
    m[k]["60D_100MNY"]+= v2[r["date"]]["60D_100MNY"]==""
for k in sorted(m): print(k,{c:round(x/m[k]["n"],2) for c,x in m[k].items() if c!="n"})

# --- ATM delta vs ATM moneyness on shared days
import statistics as st
v=[r for r in csv.DictReader(open(sys.argv[1]+"/vols_1m.csv")) if r["1M_ATM50D"] and r["30D_100MNY"]]
d=[float(r["1M_ATM50D"])-float(r["30D_100MNY"]) for r in v]
print(len(d),"jours communs; ecart ATM50D - 100MNY: moyenne",round(st.mean(d),2),"mediane",round(st.median(d),2),"p5/p95",[round(x,2) for x in st.quantiles(d,n=20)[::18]])
for r in v[::900]: print(r["date"],r["1M_10DP"],r["1M_25DP"],r["1M_ATM50D"],r["1M_25DC"],r["1M_10DC"],"|",r["30D_90MNY"],r["30D_95MNY"],r["30D_100MNY"],r["30D_105MNY"],r["30D_110MNY"])
