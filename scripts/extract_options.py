# Extract daily settlement / open interest / volume of expired ICE Brent options, strike by strike (plan C).
# Usage: python scripts/extract_options.py <bbg_dir> [CONTRACT ...]
#   <bbg_dir> holds expiries.csv and futures_by_contract.csv (e.g. data/raw/bbg_20261109).
# One CSV per contract in data/raw/options/ (resumable: existing files are skipped).
# FILL=1: for existing files, request every integer strike of the range not yet present and append it.
# Option ticker = single-digit-year root, e.g. COK22 -> "COK2C 100 Comdty"; Bloomberg resolves it to the
# most recent listing, so the resolved OPT_EXPIRE_DT is checked against the expected expiry.
import os, sys, csv, math, datetime as dt
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blp import session, bdh, bdp

SRC = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "raw", "options"); os.makedirs(OUT, exist_ok=True)
FIRST_EXPIRY, LAST_EXPIRY = "2020-11-01", dt.date.today().isoformat()
PUT_LO, PUT_HI, CALL_LO = 0.60, 1.05, 0.95                   # strike range as multiples of min/max F over the window
CALL_HI = float(os.environ.get("CALL_HI", 1.60))               # raised for very high-vol cycles (COM6: 2.2)
FINE_LO, FINE_HI, COARSE_STEP = 0.75, 1.35, 5                 # 1$ step inside [FINE_LO, FINE_HI] x F, 5$ outside
FIELDS = ["PX_SETTLE", "OPEN_INT", "VOLUME"]
FILL = os.environ.get("FILL") == "1"
COLS = ["date", "contract", "cp", "strike", "settle", "open_int", "volume"]

exp = [r for r in csv.DictReader(open(os.path.join(SRC, "expiries.csv")))]
exp = sorted(exp, key=lambda r: r["opt_expiry"])
fut = pd.read_csv(os.path.join(SRC, "futures_by_contract.csv"), index_col="date", parse_dates=True)

def root(contract):            # COK22 -> COK2 ; COF6 -> COF6 ; COF26 -> COF6
    return contract[:3] + contract[-1]

def strikes(fmin, fmax, full=False):
    ks = set()
    for k in range(math.floor(fmin * PUT_LO), math.ceil(fmax * CALL_HI) + 1):
        if full or fmin * FINE_LO <= k <= fmax * FINE_HI or k % COARSE_STEP == 0:
            ks.add(k)
    puts = [k for k in ks if k <= fmax * PUT_HI]
    calls = [k for k in ks if k >= fmin * CALL_LO]
    return sorted(puts), sorted(calls)

s = session()
only = set(sys.argv[2:])
log = open(os.path.join(OUT, "_log.txt"), "a", encoding="utf-8")
meta_path = os.path.join(OUT, "_expiries_bbg.csv")
meta_new = not os.path.exists(meta_path)
meta = open(meta_path, "a", newline=""); mw = csv.writer(meta)
if meta_new: mw.writerow(["contract", "opt_expiry_rule", "opt_expiry_bbg", "exercise"])

for i in range(1, len(exp)):
    c, prev = exp[i]["contract"], exp[i - 1]["opt_expiry"]
    e = exp[i]["opt_expiry"]
    if not (FIRST_EXPIRY <= e < LAST_EXPIRY) or (only and c not in only):
        continue
    # file name always carries a 2-digit year: "COM6.csv" is a reserved device name on Windows
    path = os.path.join(OUT, f"{c if c[-2:].isdigit() else c[:3] + '2' + c[-1]}.csv")
    if os.path.exists(path) != FILL:
        continue
    r0 = root(c)
    # check the single-digit root resolves to this contract year
    chk, _ = bdp(s, [f"{r0}C 100 Comdty", f"{r0}P 50 Comdty"], ["OPT_EXPIRE_DT", "OPT_EXER_TYP"])
    got = next((v for v in chk.values() if v.get("OPT_EXPIRE_DT")), {})
    bbg = got.get("OPT_EXPIRE_DT")
    if bbg is None or abs((bbg - dt.date.fromisoformat(e)).days) > 10:
        log.write(f"{c}: root {r0} resolves to {bbg}, expected {e}; skipped\n"); log.flush()
        print(c, "SKIPPED (resolves to", bbg, ")"); continue
    if not FILL:
        mw.writerow([c, e, bbg.isoformat(), got.get("OPT_EXER_TYP")]); meta.flush()
    start = (dt.date.fromisoformat(prev) - dt.timedelta(days=7))
    col = next((k for k in (c, c[:3] + "2" + c[-1], c[:3] + c[-1]) if k in fut.columns), None)
    window = fut.loc[str(start):e, col].dropna() if col else pd.Series(dtype=float)
    if window.empty:
        log.write(f"{c}: no futures prices in window; skipped\n"); print(c, "SKIPPED (no F)"); continue
    puts, calls = strikes(window.min(), window.max(), full=FILL)
    tick = {f"{r0}P {k} Comdty": ("P", k) for k in puts} | {f"{r0}C {k} Comdty": ("C", k) for k in calls}
    old = pd.read_csv(path) if FILL else pd.DataFrame(columns=COLS)
    have = set(zip(old.cp, old.strike.astype(int)))
    tick = {t: v for t, v in tick.items() if v not in have}
    if not tick:
        print(c, "nothing to fill"); continue
    res, err = bdh(s, list(tick), FIELDS, start.strftime("%Y%m%d"), bbg.strftime("%Y%m%d"))
    rows = []
    for t, (cp, k) in tick.items():
        d = res.get(t, {})
        for day in sorted(set().union(*[d.get(f, {}).keys() for f in FIELDS])):
            rows.append([str(day)[:10], c, cp, k] + [d.get(f, {}).get(day) for f in FIELDS])
    new = pd.DataFrame(rows, columns=COLS)
    out = pd.concat([old, new], ignore_index=True) if FILL else new
    out.sort_values(["date", "cp", "strike"]).to_csv(path, index=False)
    nerr = sum(1 for x in err if x[1] == "SECURITY_ERROR")
    log.write(f"{c}: {'FILL ' if FILL else ''}{len(tick)} tickers, {nerr} invalid, {len(rows)} rows, window {start}..{bbg}\n"); log.flush()
    print(c, len(tick), "tickers,", nerr, "invalid,", len(rows), "rows")
