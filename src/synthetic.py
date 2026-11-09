"""Synthetic ICE-Brent-like market written in exactly the real file formats.

Futures: one driving log-process (GBM, optional jumps) shared by all contracts, plus a small
constant contango per contract, so each contract has its own price level. Implied vol is constant
in time: sigma_i(x) = sigma_r + vrp + skew * x + curv * x^2, x = ln(K/F). Option settles are
Black-76 prices rounded to 0.01, both calls and puts, integer strikes.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from src.pricing import black76_price

MONTHS = "FGHJKMNQUVXZ"


def _code(delivery: pd.Timestamp, single_digit: bool) -> str:
    y = delivery.year
    yy = str(y)[-1] if single_digit and 2020 <= y <= 2029 else f"{y % 100:02d}"
    return f"CO{MONTHS[delivery.month - 1]}{yy}"


def make_synthetic(params: dict, seed: int, out_dir: str) -> None:
    rng = np.random.default_rng(seed)
    out = Path(out_dir)
    (out / "bbg").mkdir(parents=True, exist_ok=True)
    (out / "options").mkdir(parents=True, exist_ok=True)
    n, F0, sr, r = params["n_cycles"], params["F0"], params["sigma_r"], params["r"]
    start = pd.Timestamp(params["start"])
    days = pd.bdate_range(start, start + pd.DateOffset(months=n + 3))

    dt = 1 / 252
    z = rng.standard_normal(len(days))
    logret = -0.5 * sr ** 2 * dt + sr * np.sqrt(dt) * z
    jumps = rng.random(len(days)) < params["jump_prob"]
    logret += jumps * rng.choice([-1, 1], len(days)) * params["jump_size"]
    logret[0] = 0.0
    X = F0 * np.exp(np.cumsum(logret))

    # contract k: last trade = last business day of month k; option expiry 3 business days before
    month_ends = pd.date_range(start, periods=n + 1, freq="BME")
    fut, exp_rows, k_of = {}, [], {}
    for k, ltd in enumerate(month_ends):
        delivery = ltd + pd.DateOffset(months=2)
        code2 = _code(delivery, single_digit=False)
        live = days <= ltd
        fut[code2] = pd.Series(np.where(live, X * (1 + 0.002 * k), np.nan), index=days)
        opt_exp = days[days <= ltd][-4]
        exp_rows.append({"contract": code2, "code1": _code(delivery, single_digit=True),
                         "fut_last_trade": ltd.date(), "opt_expiry": opt_exp})
        k_of[code2] = k
    futures = pd.DataFrame(fut, index=days)
    futures.index.name = "date"
    futures.to_csv(out / "bbg" / "futures_by_contract.csv")
    pd.DataFrame({"date": days, "RATE_1M_USED": r * 100}).to_csv(out / "bbg" / "rates.csv", index=False)
    exp = pd.DataFrame(exp_rows)
    exp.assign(exercise="American")[["contract", "fut_last_trade", "opt_expiry", "exercise"]].to_csv(
        out / "bbg" / "expiries.csv", index=False)

    meta = []
    for i in range(1, len(exp)):
        row, prev = exp.iloc[i], exp.iloc[i - 1].opt_expiry
        c2, c1, e = row.contract, row.code1, row.opt_expiry
        win = days[(days >= prev - pd.Timedelta(days=7)) & (days <= e)]
        Fw = futures.loc[win, c2]
        strikes = np.arange(np.floor(0.6 * Fw.min()), np.ceil(1.6 * Fw.max()) + 1, params["strike_step"])
        recs = []
        for t in win:
            F, T = Fw[t], (e - t).days / 365
            x = np.log(strikes / F)
            vol = np.clip(sr + params["vrp"] + params["skew"] * x + params["curv"] * x ** 2, 0.01, None)
            for cp in ("C", "P"):
                if T > 0:
                    px = np.round(black76_price(F, strikes, T, vol, r, cp), 2)
                else:
                    px = np.round(np.maximum((F - strikes) if cp == "C" else (strikes - F), 0.0), 2)
                recs.append(pd.DataFrame({"date": t.date(), "contract": c1, "cp": cp, "strike": strikes.astype(int),
                                          "settle": px, "open_int": 1000.0, "volume": 100.0}))
        pd.concat(recs).sort_values(["date", "cp", "strike"]).to_csv(out / "options" / f"{c2}.csv", index=False)
        meta.append({"contract": c1, "opt_expiry_rule": e.date(), "opt_expiry_bbg": e.date(), "exercise": "American"})
    pd.DataFrame(meta).to_csv(out / "options" / "_expiries_bbg.csv", index=False)
