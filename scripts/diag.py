import pandas as pd, sys
D=sys.argv[1]
v=pd.read_csv(D+"/vols_1m.csv",index_col=0,parse_dates=True); ex=pd.read_csv(D+"/expiries.csv",parse_dates=["opt_expiry"])
print("Manquants 1M_ATM50D par an:"); print(v["1M_ATM50D"].isna().groupby(v.index.year).agg(['sum','size']).T.to_string())
cal=v.index; exps=ex.opt_expiry.sort_values().values
import numpy as np
pos=np.searchsorted(exps,cal.values)  # next expiry index
nxt=pd.Series(exps[np.minimum(pos,len(exps)-1)],index=cal)
bd_to_exp=pd.Series([((cal>t)&(cal<=n)).sum() for t,n in zip(cal,nxt)],index=cal)
d=v["1M_25DC"].dropna().diff().abs()
big=d[d>20].index
print("Sauts 25DC >20 : jours de bourse avant la prochaine échéance options :"); print(bd_to_exp[big].value_counts().sort_index().to_string())
print("Distribution de base:", bd_to_exp.value_counts(normalize=True).sort_index().head(5).round(3).to_dict())
miss=v["1M_ATM50D"].isna()
print("Taux de manquants selon jours avant échéance:"); print(miss.groupby(bd_to_exp.clip(upper=25)).mean().round(2).to_string())
print("par jour de semaine:", miss.groupby(cal.dayofweek).mean().round(2).to_dict())
