# Exploratory diagnostics run on 2026-10-10 (stdlib only). Usage: python scripts/diag_gaps.py <data_dir>
# 1) gaps/jumps by business days to option expiry
import csv,sys,collections,datetime as dt
D=sys.argv[1]
v=list(csv.DictReader(open(D+"/vols_1m.csv")))
ex=sorted(r["opt_expiry"] for r in csv.DictReader(open(D+"/expiries.csv")))
cols=["1M_10DP","1M_25DP","1M_ATM50D","1M_25DC","1M_10DC","30D_100MNY"]
yr=collections.defaultdict(lambda:[0,0])
for r in v:
    y=r["date"][:4]; yr[y][1]+=1
    if r["1M_ATM50D"]=="": yr[y][0]+=1
print("ATM50D manquants/an:",{y:f"{a}/{b}" for y,(a,b) in sorted(yr.items())})
first={c:next((r["date"] for r in v if r[c]!=""),None) for c in cols}; last={c:next((r["date"] for r in reversed(v) if r[c]!=""),None) for c in cols}
print("premiere/derniere date:",{c:(first[c],last[c]) for c in cols})
import bisect
dates=[r["date"] for r in v]
def bd(t):
    n=ex[bisect.bisect_right(ex,t)] if bisect.bisect_right(ex,t)<len(ex) else None
    return sum(1 for d in dates if t<d<=n) if n else None
jumps=collections.Counter(); prev=None
for r in v:
    x=r["1M_25DC"]
    if x and prev and abs(float(x)-float(prev[1]))>5: jumps[min(bd(r["date"]),25)]+=1
    if x: prev=(r["date"],x)
print("sauts 25DC >5pts par jours-avant-echeance:",dict(sorted(jumps.items())))
miss=collections.defaultdict(lambda:[0,0])
for r in v[:]:
    if r["date"]>"2026-09-01": break
    k=min(bd(r["date"]),25); miss[k][1]+=1; miss[k][0]+= r["1M_ATM50D"]==""
print("taux manquant ATM par jours-avant-echeance:",{k:round(a/b,2) for k,(a,b) in sorted(miss.items())})
e=list(csv.DictReader(open(D+"/expiries.csv")))
print("exercise:",collections.Counter(r["exercise"] for r in e),"rule_matches:",collections.Counter(r["rule_matches_bbg"] for r in e))
