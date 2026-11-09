"""Load the raw Bloomberg exports into one Market object with canonical contract codes.

Canonical code: "CO" + month letter + 4-digit year (COF6, COF26, COF2026 -> COF2026).
Gaps are reported, never filled.
"""
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.config import ROOT

log = logging.getLogger(__name__)
_CODE = re.compile(r"^(CO[FGHJKMNQUVXZ])(\d{1,2}|\d{4})$")


def canonical(code: str, single_digit_decade: int = 2020) -> str:
    m = _CODE.match(str(code).strip())
    if not m:
        raise ValueError(f"not a Brent contract code: {code!r}")
    root, y = m.groups()
    year = single_digit_decade + int(y) if len(y) == 1 else (2000 + int(y) if len(y) == 2 else int(y))
    return f"{root}{year}"


@dataclass
class Market:
    futures: pd.DataFrame            # index date, columns canonical contracts, $/bbl settle
    rates: pd.Series                 # decimal, index date
    expiries: pd.DataFrame           # index canonical contract; opt_expiry, exercise
    options: pd.DataFrame            # date, contract, cp, strike, settle, open_int, volume
    regimes: pd.DataFrame | None = None


def _abs(p) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def load_market(cfg: dict, bbg_dir: str | None = None, options_dir: str | None = None) -> Market:
    decade = cfg["contract"]["single_digit_decade"]
    canon = lambda c: canonical(c, decade)
    bbg = _abs(bbg_dir or cfg["paths"]["bbg_dir"])
    opt = _abs(options_dir or cfg["paths"]["options_dir"])

    fut = pd.read_csv(bbg / "futures_by_contract.csv", index_col="date", parse_dates=True)
    fut = fut.T.groupby(fut.columns.map(canon)).first().T          # merge COF6 / COF26 if both exist
    fut = fut.dropna(how="all").sort_index()
    fut = fut[sorted(fut.columns, key=lambda c: (c[-4:], "FGHJKMNQUVXZ".index(c[2])))]

    rates = pd.read_csv(bbg / "rates.csv", index_col="date", parse_dates=True)["RATE_1M_USED"] / 100
    rates = rates.dropna()

    exp = pd.read_csv(opt / "_expiries_bbg.csv", parse_dates=["opt_expiry_bbg"])
    exp["contract"] = exp.contract.map(canon)
    expiries = (exp.rename(columns={"opt_expiry_bbg": "opt_expiry"})
                .drop_duplicates("contract", keep="last").set_index("contract")[["opt_expiry", "exercise"]])
    expiries["source"] = "bbg_option"
    # contracts without option files (e.g. COF2021) still bound the next cycle: take expiries.csv
    allx = pd.read_csv(bbg / "expiries.csv", parse_dates=["opt_expiry"])
    allx["contract"] = allx.contract.map(canon)
    extra = allx[~allx.contract.isin(expiries.index)].set_index("contract")[["opt_expiry", "exercise"]]
    extra["source"] = "expiries_csv"
    expiries = pd.concat([expiries, extra]).sort_values("opt_expiry")

    frames = [pd.read_csv(f, parse_dates=["date"]) for f in sorted(opt.glob("CO*.csv"))]
    options = pd.concat(frames, ignore_index=True)
    options["contract"] = options.contract.map(canon)
    options["strike"] = options.strike.astype(float)
    n0 = len(options)
    options = options.drop_duplicates(["date", "contract", "cp", "strike"], keep="first")
    if len(options) < n0:
        log.warning("dropped %d duplicated option rows", n0 - len(options))
    options = options.sort_values(["contract", "date", "cp", "strike"]).reset_index(drop=True)

    reg_path = bbg / "regimes.csv"
    regimes = pd.read_csv(reg_path, index_col="date", parse_dates=True) if reg_path.exists() else None
    return Market(fut, rates, expiries, options, regimes)


def quality_report(m: Market) -> pd.DataFrame:
    rows = []
    for c, g in m.options.groupby("contract"):
        f = m.futures[c].reindex(g.date.unique()) if c in m.futures else pd.Series(dtype=float)
        rows.append({"contract": c, "n_days": g.date.nunique(), "n_strikes": g.strike.nunique(),
                     "missing_settle_share": g.settle.isna().mean(),
                     "F_min": f.min(), "F_max": f.max(), "F_missing_days": int(f.isna().sum())})
    return pd.DataFrame(rows).set_index("contract")
