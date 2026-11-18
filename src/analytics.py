"""Performance analytics on trades_summary: metrics, regimes, sensitivities, VRP, liquidity.

All metrics use monthly net PnL in dollars (one value per cycle). Sharpe uses r = 0 because the
PnL of a delta-hedged option position is already an excess return.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import load_config

DOLLAR_COLS = ["premium", "pnl_opt", "pnl_hdg", "cost_opt", "cost_hdg", "pnl_net", "n_contracts"]
COMBOS = {"STR25": ("P25", "C25"), "STR10": ("P10", "C10")}


def add_combos(summary: pd.DataFrame) -> pd.DataFrame:
    """Append STR25 = P25 + C25 and STR10 = P10 + C10 (short strangles), summing $ columns."""
    out = [summary]
    for name, legs in COMBOS.items():
        sub = summary[summary["leg"].isin(legs)]
        keys = ["cycle_id", "contract", "variant", "entry_date", "expiry_date"]
        g = sub.groupby(keys, sort=False)
        # a strangle needs both legs in the cycle
        agg = g[DOLLAR_COLS].sum()
        agg["sigma_entry"] = g["sigma_entry"].mean()
        agg["sigma_realised"] = g["sigma_realised"].mean()
        agg["vrp"] = g["vrp"].mean()
        agg["missing_days"] = g["missing_days"].max()
        agg["open_int_entry"] = g["open_int_entry"].min()
        agg["volume_entry"] = g["volume_entry"].min()
        agg = agg[g.size() == len(legs)].reset_index()
        agg["leg"] = name
        out.append(agg)
    return pd.concat(out, ignore_index=True)


def metrics(pnl: pd.Series, vega_target: float, premium: float = np.nan) -> dict:
    """Metrics of a monthly PnL series (dollars).

    var95 and cvar95 are positive losses: -5th percentile, and minus the mean of the PnL at or
    below that percentile. max_dd_months_premium = max drawdown / mean monthly premium (if given).
    vega_target is kept for the "multiples of target vega" reading (ann_return / vega_target).
    """
    x = pd.Series(pnl, dtype=float).dropna().reset_index(drop=True)
    n = len(x)
    mean, sd = x.mean(), x.std(ddof=1)
    sr_m = mean / sd if sd > 0 else np.nan
    cum = x.cumsum()
    max_dd = float((cum.cummax().clip(lower=0) - cum).max()) if n else np.nan
    # peak includes the starting value 0
    downside = np.sqrt(np.mean(np.minimum(x, 0.0) ** 2))
    q = np.quantile(x, 0.05)
    ann_ret = mean * 12
    return {
        "ann_return": ann_ret,
        "ann_return_vega": ann_ret / vega_target,
        "ann_vol": sd * np.sqrt(12),
        "sharpe": sr_m * np.sqrt(12),
        "sharpe_se": np.sqrt((1 + sr_m ** 2 / 2) / n) * np.sqrt(12) if n else np.nan,
        "sortino": mean / downside * np.sqrt(12) if downside > 0 else np.nan,
        "max_dd": max_dd,
        "max_dd_months_premium": max_dd / premium if premium and not np.isnan(premium) else np.nan,
        "calmar": ann_ret / max_dd if max_dd > 0 else np.nan,
        "skew": x.skew(),
        "kurt": x.kurt(),
        "pct_positive": float((x > 0).mean()),
        "worst": x.min(),
        "best": x.max(),
        "var95": -q,
        "cvar95": -x[x <= q].mean(),
        "n": n,
    }


def _series(df: pd.DataFrame) -> pd.Series:
    return df.sort_values("entry_date")["pnl_net"]


def metrics_table(summary: pd.DataFrame, variant: str, vega_target: float = 10000.0) -> pd.DataFrame:
    """One row per leg for one variant."""
    rows = []
    sub = summary[summary["variant"] == variant]
    for leg, g in sub.groupby("leg", sort=False):
        prem = g["premium"].abs().mean()
        rows.append({"leg": leg, **metrics(_series(g), vega_target, prem)})
    return pd.DataFrame(rows)


def regime_label(date: pd.Timestamp, regimes: dict) -> str:
    """Name of the regime range containing date, "calm" outside all ranges."""
    d = pd.Timestamp(date)
    for name, (start, end) in regimes.items():
        if pd.Timestamp(start) <= d <= pd.Timestamp(end):
            return name
    return "calm"


def metrics_by_regime(summary: pd.DataFrame, regimes: dict, variants=("base", "unhedged"),
                      vega_target: float = 10000.0) -> pd.DataFrame:
    """Metrics per variant x regime x leg; a cycle belongs to the regime of its entry date.
    Small n per regime: read Sharpe with care, mean PnL and worst month are more robust."""
    s = summary[summary["variant"].isin(variants)].copy()
    s["regime"] = s["entry_date"].map(lambda d: regime_label(d, regimes))
    rows = []
    for (variant, regime, leg), g in s.groupby(["variant", "regime", "leg"], sort=False):
        m = metrics(_series(g), vega_target, g["premium"].abs().mean())
        rows.append({"variant": variant, "regime": regime, "leg": leg, "mean_pnl": g["pnl_net"].mean(), **m})
    return pd.DataFrame(rows)


def sensitivity_table(summary: pd.DataFrame) -> pd.DataFrame:
    """Sharpe per leg (rows) x variant (columns)."""
    out = {}
    for variant, g in summary.groupby("variant", sort=False):
        out[variant] = {leg: metrics(_series(gl), 1.0)["sharpe"] for leg, gl in g.groupby("leg", sort=False)}
    return pd.DataFrame(out)


def vrp_stats(summary: pd.DataFrame, variant: str = "base") -> pd.DataFrame:
    """Mean, median and share of positive VRP (sigma_entry - sigma_realised, decimal) per leg."""
    g = summary[summary["variant"] == variant].groupby("leg", sort=False)["vrp"]
    return pd.DataFrame({"mean": g.mean(), "median": g.median(), "pct_positive": g.apply(lambda v: (v > 0).mean())})


def liquidity_table(summary: pd.DataFrame, variant: str = "base") -> pd.DataFrame:
    """Median and 10th percentile of entry-day open interest and volume per leg."""
    g = summary[summary["variant"] == variant].groupby("leg", sort=False)
    return pd.DataFrame({
        "open_int_median": g["open_int_entry"].median(),
        "open_int_p10": g["open_int_entry"].quantile(0.10),
        "volume_median": g["volume_entry"].median(),
        "volume_p10": g["volume_entry"].quantile(0.10),
    })


def sharpe_diff_bootstrap(summary: pd.DataFrame, variant: str = "base", n_boot: int = 5000,
                          seed: int = 0) -> pd.DataFrame:
    """Paired bootstrap of the annualised Sharpe difference for every pair of legs.

    Months are resampled with replacement, keeping the legs of a month together, so the
    correlation between legs is preserved. diff = Sharpe(leg_a) - Sharpe(leg_b) on the sample;
    se = standard deviation of the bootstrapped differences; p_flip = share of draws whose sign
    differs from the observed difference (small p_flip = robust ranking).
    """
    sub = summary[summary["variant"] == variant]
    wide = sub.pivot_table(index="entry_date", columns="leg", values="pnl_net").dropna()
    legs = [l for l in sub["leg"].drop_duplicates() if l in wide.columns]
    x = wide[legs].to_numpy(dtype=float)
    n = len(x)
    idx = np.random.default_rng(seed).integers(0, n, size=(n_boot, n))
    draws = x[idx]                                   # (n_boot, n, n_legs)
    sr_boot = draws.mean(axis=1) / draws.std(axis=1, ddof=1) * np.sqrt(12)
    sr = x.mean(axis=0) / x.std(axis=0, ddof=1) * np.sqrt(12)
    rows = []
    for i in range(len(legs)):
        for j in range(i + 1, len(legs)):
            d = sr_boot[:, i] - sr_boot[:, j]
            obs = sr[i] - sr[j]
            rows.append({"leg_a": legs[i], "leg_b": legs[j], "diff": obs, "se": d.std(ddof=1),
                         "p_flip": float((np.sign(d) != np.sign(obs)).mean())})
    return pd.DataFrame(rows)


def cycle_returns(daily: pd.DataFrame) -> pd.Series:
    """Log return of the underlying future over each cycle (first to last F of the ATM base leg)."""
    a = daily[(daily["variant"] == "base") & (daily["leg"] == "ATM")].sort_values("date")
    g = a.groupby("cycle_id")["F"]
    return np.log(g.last() / g.first())


def directional_table(summary: pd.DataFrame, ret: pd.Series) -> pd.DataFrame:
    """Link between each leg's per-cycle PnL and the underlying's move, hedged vs unhedged.

    corr_*: correlation of pnl_net with the cycle log return; slope_unh: PnL change (currency units)
    per +1% move; mean PnL on up cycles / down cycles (ret > 0 / <= 0) for each variant.
    """
    rows = []
    for leg in summary["leg"].drop_duplicates():
        row = {"leg": leg, "n_up": int((ret > 0).sum()), "n_down": int((ret <= 0).sum())}
        for tag, variant in (("hed", "base"), ("unh", "unhedged")):
            s = summary[(summary["variant"] == variant) & (summary["leg"] == leg)]
            pnl = s.set_index("cycle_id")["pnl_net"].reindex(ret.index)
            row[f"corr_{tag}"] = float(np.corrcoef(ret, pnl)[0, 1])
            row[f"{tag}_up"] = float(pnl[ret > 0].mean())
            row[f"{tag}_down"] = float(pnl[ret <= 0].mean())
            if tag == "unh":
                row["slope_unh"] = float(np.polyfit(ret * 100, pnl, 1)[0])
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    cfg = load_config()
    vt = cfg["sizing"]["vega_target"]
    s = pd.read_csv(root / cfg["paths"]["processed_dir"] / "trades_summary.csv",
                    parse_dates=["entry_date", "expiry_date"])
    s = add_combos(s)
    tables = root / cfg["paths"]["outputs_dir"] / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    metrics_table(s, "base", vt).to_csv(tables / "metrics_hedged.csv", index=False)
    metrics_table(s, "unhedged", vt).to_csv(tables / "metrics_unhedged.csv", index=False)
    metrics_by_regime(s, cfg["regimes"], vega_target=vt).to_csv(tables / "metrics_by_regime.csv", index=False)
    sensitivity_table(s).to_csv(tables / "sensitivities.csv")
    vrp_stats(s).to_csv(tables / "vrp_stats.csv")
    liquidity_table(s).to_csv(tables / "liquidity.csv")
    daily = pd.read_csv(root / cfg["paths"]["processed_dir"] / "trades_daily.csv",
                        usecols=["date", "cycle_id", "leg", "variant", "F"], parse_dates=["date"])
    directional_table(s, cycle_returns(daily)).to_csv(tables / "directional.csv", index=False)
    bs = cfg["analytics"]
    sharpe_diff_bootstrap(s, "base", bs["bootstrap_n"], bs["bootstrap_seed"]).to_csv(
        tables / "sharpe_diff.csv", index=False)


if __name__ == "__main__":
    main()
