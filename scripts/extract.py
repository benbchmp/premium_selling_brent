import os, sys, datetime as dt, pandas as pd
from blp import *

OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
S, E = "20091201", dt.date.today().strftime("%Y%m%d")
s = session(); log = []

def frame(res, mapping):
    cols = {name: pd.Series(res.get(sec, {}).get(f, {}), dtype=object) for (sec, f), name in mapping.items()}
    df = pd.DataFrame(cols); df.index = pd.to_datetime(df.index); df.index.name = "date"
    return df.sort_index()

# ---------- A1 futures génériques ----------
gen = ["CO1 Comdty", "CO2 Comdty", "CO3 Comdty"]
r, e = bdh(s, gen, ["PX_SETTLE", "PX_LAST", "FUT_CUR_GEN_TICKER", "PX_BID", "PX_ASK", "VOLUME", "OPEN_INT"], S, E); log += e
m = {}
for g in gen:
    n = g.split()[0]
    m[(g, "PX_SETTLE")] = f"{n}_settle"; m[(g, "PX_LAST")] = f"{n}_last"; m[(g, "FUT_CUR_GEN_TICKER")] = f"{n}_contract"
m.update({("CO1 Comdty", "PX_BID"): "CO1_bid", ("CO1 Comdty", "PX_ASK"): "CO1_ask",
          ("CO1 Comdty", "VOLUME"): "CO1_volume", ("CO1 Comdty", "OPEN_INT"): "CO1_open_int"})
fut = frame(r, m)
for col in fut.columns:
    if not col.endswith("_contract"): fut[col] = pd.to_numeric(fut[col])
cal = fut.index  # calendrier des jours de bourse ICE Brent

# ---------- A1 contrats individuels ----------
r, e = bdp(s, ["CO1 Comdty"], ["FUT_CHAIN"], {"INCLUDE_EXPIRED_CONTRACTS": "Y", "CHAIN_DATE": E}); log += e
chain = [x[0] for x in r["CO1 Comdty"]["FUT_CHAIN"]]
r, e = bdp(s, chain, ["FUT_LAST_TRADE_DT", "FUT_FIRST_TRADE_DT"]); log += e
c = pd.DataFrame(r).T
c["FUT_LAST_TRADE_DT"] = pd.to_datetime(c["FUT_LAST_TRADE_DT"])
c = c[(c.FUT_LAST_TRADE_DT >= pd.Timestamp(S)) &
      (c.FUT_LAST_TRADE_DT <= pd.Timestamp.today() + pd.Timedelta(days=400))].sort_values("FUT_LAST_TRADE_DT")
contracts = list(c.index)
r, e = bdh(s, contracts, ["PX_SETTLE", "PX_LAST"], S, E); log += e
by_c = frame(r, {(k, "PX_SETTLE"): k.split()[0] for k in contracts})
by_c_last = frame(r, {(k, "PX_LAST"): k.split()[0] for k in contracts})
fallback = []
for k in by_c.columns:
    by_c[k] = pd.to_numeric(by_c[k])
    miss = by_c[k].isna() & by_c_last[k].notna()
    if miss.any():
        by_c.loc[miss, k] = pd.to_numeric(by_c_last.loc[miss, k]); fallback.append((k, int(miss.sum())))
by_c = by_c.reindex(cal)

# ---------- A2 échéances options ----------
today = pd.Timestamp.today().normalize()
live = [k for k in contracts if c.loc[k, "FUT_LAST_TRADE_DT"] >= today]
r, e = bdp(s, live, ["OPT_CHAIN"]); log += e
opt_of = {k: v["OPT_CHAIN"][len(v["OPT_CHAIN"]) // 2][0] for k, v in r.items() if v.get("OPT_CHAIN")}
r, e = bdp(s, list(opt_of.values()), ["OPT_EXPIRE_DT", "OPT_EXER_TYP"]); log += e
bbg_exp = {k: r.get(o, {}).get("OPT_EXPIRE_DT") for k, o in opt_of.items()}
exer = {k: r.get(o, {}).get("OPT_EXER_TYP") for k, o in opt_of.items()}
rows = []
for k in contracts:
    ltd = c.loc[k, "FUT_LAST_TRADE_DT"]
    past = cal[cal < ltd]
    rule = past[-3] if ltd <= cal[-1] else ltd - pd.offsets.BDay(3)
    b = bbg_exp.get(k)
    rows.append(dict(contract=k.split()[0], fut_first_trade=c.loc[k, "FUT_FIRST_TRADE_DT"], fut_last_trade=ltd.date(),
                     opt_expiry_rule_3bd=rule.date(), opt_expiry_bloomberg=b, opt_expiry=b if b else rule.date(),
                     source="Bloomberg OPT_EXPIRE_DT" if b else "Règle ICE : 3 jours de bourse avant LTD",
                     rule_matches_bbg=None if not b else b == rule.date(), exercise=exer.get(k)))
exp = pd.DataFrame(rows)

# ---------- A3 / B vols ----------
d1 = ["PUT_IMP_VOL_10DELTA_DFLT", "PUT_IMP_VOL_25DELTA_DFLT", "CALL_IMP_VOL_50DELTA_DFLT", "CALL_IMP_VOL_25DELTA_DFLT", "CALL_IMP_VOL_10DELTA_DFLT"]
lab = ["10DP", "25DP", "ATM50D", "25DC", "10DC"]
mny = ["90.0", "95.0", "100.0", "105.0", "110.0"]
f1 = [f"1M_{x}" for x in d1] + [f"30DAY_IMPVOL_{p}%MNY_DF" for p in mny]
f2 = [f"2M_{x}" for x in d1] + [f"60DAY_IMPVOL_{p}%MNY_DF" for p in mny] + ["3MTH_IMPVOL_100.0%MNY_DF"]
r, e = bdh(s, ["CO1 Comdty"], f1 + f2, S, E); log += e
v1 = frame(r, {**{("CO1 Comdty", f"1M_{x}"): f"1M_{l}" for x, l in zip(d1, lab)},
               **{("CO1 Comdty", f"30DAY_IMPVOL_{p}%MNY_DF"): f"30D_{p[:-2]}MNY" for p in mny}}).apply(pd.to_numeric).reindex(cal)
v2 = frame(r, {**{("CO1 Comdty", f"2M_{x}"): f"2M_{l}" for x, l in zip(d1, lab)},
               **{("CO1 Comdty", f"60DAY_IMPVOL_{p}%MNY_DF"): f"60D_{p[:-2]}MNY" for p in mny},
               ("CO1 Comdty", "3MTH_IMPVOL_100.0%MNY_DF"): "3M_ATM100MNY"}).apply(pd.to_numeric).reindex(cal)
v2 = v2.dropna(axis=1, how="all")

# ---------- A4 taux + C régimes ----------
r, e = bdh(s, ["US0001M Index", "SOFRRATE Index", "USGG1M Index", "OVX Index", "VIX Index"], ["PX_LAST"], S, E); log += e
rt = frame(r, {("US0001M Index", "PX_LAST"): "USD_LIBOR_1M", ("SOFRRATE Index", "PX_LAST"): "SOFR",
               ("USGG1M Index", "PX_LAST"): "UST_BILL_1M"}).apply(pd.to_numeric).reindex(cal).ffill(limit=5)
rt["RATE_1M_USED"] = rt["USD_LIBOR_1M"].where(rt.index < "2022-01-01", rt["UST_BILL_1M"]).fillna(rt["UST_BILL_1M"])
reg = frame(r, {("OVX Index", "PX_LAST"): "OVX", ("VIX Index", "PX_LAST"): "VIX"}).apply(pd.to_numeric).reindex(cal)
reg["ATM_1M"] = v1["1M_ATM50D"]; reg["ATM_3M"] = v2.get("3M_ATM100MNY")
reg["VOL_TERM_3M_MINUS_1M"] = reg.ATM_3M - reg.ATM_1M
reg["CO1_MINUS_CO3"] = fut.CO1_settle - fut.CO3_settle

# ---------- Contrôles ----------
crises = [("2014-06-01", "2016-03-31"), ("2020-02-15", "2020-06-30"), ("2022-02-01", "2022-06-30")]
incrisis = pd.Series(False, index=cal)
for a, b in crises: incrisis |= (cal >= a) & (cal <= b)
qc = []
for name, df in [("futures", fut), ("vols_1m", v1), ("vols_2m", v2), ("rates", rt), ("regimes", reg)]:
    for col in df.columns:
        x = df[col]; fv = x.first_valid_index()
        qc.append(dict(fichier=name, colonne=col, premiere_date=fv.date() if fv is not None else None,
                       derniere_date=x.last_valid_index().date() if fv is not None else None,
                       n_valeurs=int(x.notna().sum()), n_manquants_total=int(x.isna().sum()),
                       n_manquants_apres_debut=int(x[fv:].isna().sum()) if fv is not None else None))
qc = pd.DataFrame(qc)
allv = pd.concat([v1, v2], axis=1); jumps = []
for col in allv.columns:
    x = allv[col].dropna(); d = x.diff()
    for t in d[d.abs() > 20].index:
        jumps.append(dict(serie=col, date=t.date(), variation=round(d[t], 2), niveau=round(x[t], 2), en_crise=bool(incrisis[t])))
jumps = pd.DataFrame(jumps, columns=["serie", "date", "variation", "niveau", "en_crise"])
sm = v1.dropna(subset=["1M_10DP", "1M_25DP", "1M_10DC", "1M_25DC", "1M_ATM50D"])
smile = pd.DataFrame([dict(test=t, n_jours=len(sm), n_violations=int((sm[a] < sm[b]).sum())) for t, a, b in
                      [("10DP >= 25DP", "1M_10DP", "1M_25DP"), ("10DC >= 25DC", "1M_10DC", "1M_25DC"),
                       ("25DP >= ATM", "1M_25DP", "1M_ATM50D"), ("25DC >= ATM", "1M_25DC", "1M_ATM50D")]])
ltd = dict(zip(exp.contract, pd.to_datetime(exp.fut_last_trade)))
rolls = []
g = fut["CO1_contract"].dropna()
for t, prev, new in zip(g.index[1:], g.values[:-1], g.values[1:]):
    if prev != new:
        l = ltd.get(prev); nxt = cal[cal > l][0] if l is not None and (cal > l).any() else None
        rolls.append(dict(date_roll=t.date(), ancien=prev, nouveau=new, ltd_ancien=l.date() if l is not None else None,
                          jour_bourse_apres_ltd=nxt.date() if nxt is not None else None, coherent=bool(nxt == t)))
rolls = pd.DataFrame(rolls)

# ---------- Écriture ----------
def w(df, n): df.to_csv(os.path.join(OUT, n), float_format="%.6g")
w(fut, "futures.csv"); w(by_c, "futures_by_contract.csv"); exp.to_csv(os.path.join(OUT, "expiries.csv"), index=False)
w(v1, "vols_1m.csv"); w(v2, "vols_2m.csv"); w(rt, "rates.csv"); w(reg, "regimes.csv")
with pd.ExcelWriter(os.path.join(OUT, "brent_vrp_data.xlsx"), engine="openpyxl") as x:
    for df, n, idx in [(fut, "futures", 1), (by_c, "futures_by_contract", 1), (exp, "expiries", 0), (v1, "vols_1m", 1),
                       (v2, "vols_2m", 1), (rt, "rates", 1), (reg, "regimes", 1), (qc, "QC_manquants", 0),
                       (jumps, "QC_sauts_vol", 0), (smile, "QC_smile", 0), (rolls, "QC_rolls", 0)]:
        (df.reset_index() if idx else df).to_excel(x, sheet_name=n, index=False)

print("contrats:", len(contracts), contracts[0], contracts[-1]); print("fallback PX_LAST:", fallback)
print("exceptions:", [x for x in log if "SECURITY_ERROR" in x or "Invalid" in str(x)][:20])
print(qc.to_string()); print(smile.to_string())
print("sauts>20 hors crise:", int((~jumps.en_crise).sum()), "en crise:", int(jumps.en_crise.sum()))
print(jumps[~jumps.en_crise].to_string())
print("rolls:", len(rolls), "incohérents:", int((~rolls.coherent).sum())); print(rolls[~rolls.coherent].to_string())
print(exp[exp.opt_expiry_bloomberg.notna()][["contract", "fut_last_trade", "opt_expiry_rule_3bd", "opt_expiry_bloomberg", "rule_matches_bbg", "exercise"]].to_string())
