"""Backtest engine: sell one listed option per cycle and leg, mark it to its real settlement,
hedge with the same futures contract (spec sections 3 to 5).

Sign conventions: we are SHORT the option; pnl_opt = -(V_t - V_prev) * n * size;
hedge_bbl = +delta_hedge * n * size (long futures for a short call); pnl_hdg = hedge * dF.
"""
import logging

import numpy as np
import pandas as pd

from src.cycles import build_cycles
from src.data_loader import Market
from src.pricing import bachelier_greeks, black76_greeks, normal_vol_from_black
from src.smile import Smile

log = logging.getLogger(__name__)


class _SmileCache:
    """Smile per (contract, date, method); None when the day has too few usable quotes."""

    def __init__(self, m: Market, smile_cfg: dict):
        self.m, self.cfg, self.store = m, smile_cfg, {}
        self.by_cd = {k: g for k, g in m.options.groupby(["contract", "date"])}

    def quotes(self, contract, date) -> pd.DataFrame:
        return self.by_cd.get((contract, date), self.m.options.iloc[:0])

    def get(self, contract, date, F, T, r, method):
        key = (contract, date, method)
        if key not in self.store:
            try:
                self.store[key] = Smile.from_quotes(self.quotes(contract, date), F, T, r, self.cfg["min_option_price"],
                                                    self.cfg["vol_min"], self.cfg["vol_max"], method)
            except ValueError as e:
                log.info("no smile %s %s: %s", contract, date.date(), e)
                self.store[key] = None
        return self.store[key]


def _greeks(model, F, K, T, sigma, r, cp) -> dict:
    if model == "bachelier":
        return bachelier_greeks(F, K, T, normal_vol_from_black(F, K, T, sigma, r, cp), r, cp)
    return black76_greeks(F, K, T, sigma, r, cp)


def select_strike(smile: Smile, quotes: pd.DataFrame, cp: str, target: float) -> tuple[float, float]:
    """Listed strike (valid settle) nearest to the target-delta strike; ATM (call, 0.5) uses K* = F."""
    k_star = smile.F if (cp == "C" and target == 0.5) else smile.strike_for_delta(target)
    listed = quotes[(quotes.cp == cp) & quotes.settle.notna() & (quotes.settle > 0)].strike.to_numpy()
    if len(listed) == 0:
        raise ValueError("no listed strike with a settle")
    K = float(listed[np.argmin(np.abs(listed - k_star))])
    return K, float(black76_greeks(smile.F, K, smile.T, smile.vol(K), smile.r, cp)["delta_fwd"])


def _last_of_week(dates: pd.DatetimeIndex) -> set:
    s = pd.Series(dates, index=dates)
    return set(s.groupby([dates.isocalendar().year, dates.isocalendar().week]).max())


def run_leg(m: Market, cycle: pd.Series, leg: str, variant: dict, cfg: dict, cache: _SmileCache | None = None) -> pd.DataFrame:
    cache = cache or _SmileCache(m, cfg["smile"])
    spec = cfg["legs"][leg]
    cp, target = spec["cp"], spec["delta"]
    size = cfg["contract"]["size_bbl"]
    c, t0, exp = cycle.contract, cycle.entry_date, cycle.expiry_date
    cost_bbl = (cfg["costs"]["fut_half_tick"] + cfg["costs"]["fut_fee_per_contract"] / size) * variant["fut_cost_mult"]
    hedge_mode, model = variant["hedge"], variant["hedge_model"]

    F = m.futures[c]
    days = F.loc[t0:exp].dropna().index
    if exp not in days:
        log.warning("%s: no futures settle on expiry %s, last available used", c, exp.date())
    rebal_days = _last_of_week(days) if hedge_mode == "weekly" else None
    T = lambda t: (exp - t).days / 365
    rate = lambda t: float(m.rates.asof(t))

    F0 = F[t0]
    smile0 = cache.get(c, t0, F0, T(t0), rate(t0), variant["smile"])
    if smile0 is None:
        raise ValueError(f"{c}: no smile on entry {t0.date()}")
    q0 = cache.quotes(c, t0)
    K, delta_achieved = select_strike(smile0, q0, cp, target)
    is_atm = cp == "C" and target == 0.5                          # ATM forward: delta ~0.52-0.56 by convention
    if not is_atm and abs(delta_achieved - target) > cfg["backtest"]["delta_warn_tol"]:
        log.warning("%s %s: delta achieved %.3f vs target %.2f (K=%g)", c, leg, delta_achieved, target, K)
    row0 = q0[(q0.cp == cp) & (q0.strike == K)].iloc[0]
    sigma = smile0.vol(K)
    g = _greeks(model, F0, K, T(t0), sigma, rate(t0), cp)
    vega_b76 = black76_greeks(F0, K, T(t0), sigma, rate(t0), cp)["vega"]
    n = cfg["sizing"]["vega_target"] / (vega_b76 / 100 * size)
    h = g["delta_hedge"] * n * size if hedge_mode != "none" else 0.0
    V_prev, F_prev = float(row0.settle), F0

    rows = [dict(date=t0, F=F0, K=K, sigma=sigma, V=V_prev, delta_hedge=g["delta_hedge"], gamma=g["gamma"],
                 vega=g["vega"], hedge_bbl=h, pnl_opt=0.0, pnl_hdg=0.0, cost_hdg=abs(h) * cost_bbl,
                 rebalanced=True, missing=False)]
    for t in days[1:]:
        Ft = F[t]
        is_exp = t == days[-1]
        if is_exp:
            Vt = max(Ft - K, 0.0) if cp == "C" else max(K - Ft, 0.0)
        else:
            q = cache.quotes(c, t)
            s = q[(q.cp == cp) & (q.strike == K)].settle
            Vt = float(s.iloc[0]) if len(s) and pd.notna(s.iloc[0]) else np.nan
        if np.isnan(Vt):
            log.info("%s %s: no settle for K=%g on %s, carried", c, leg, K, t.date())
            rows.append(dict(date=t, F=Ft, K=K, sigma=sigma, V=np.nan, delta_hedge=g["delta_hedge"], gamma=g["gamma"],
                             vega=g["vega"], hedge_bbl=h, pnl_opt=0.0, pnl_hdg=0.0, cost_hdg=0.0,
                             rebalanced=False, missing=True))
            continue
        pnl_opt = -(Vt - V_prev) * n * size
        pnl_hdg = h * (Ft - F_prev)
        V_prev, F_prev = Vt, Ft
        cost, rebal = 0.0, False
        if is_exp:
            h, rebal = 0.0, True                                   # hedge closed at F_T, no extra cost
        else:
            sm = cache.get(c, t, Ft, T(t), rate(t), variant["smile"])
            if sm is not None:
                sigma = sm.vol(K)
            g = _greeks(model, Ft, K, T(t), sigma, rate(t), cp)
            if hedge_mode == "daily" or (hedge_mode == "weekly" and t in rebal_days):
                h_new = g["delta_hedge"] * n * size
                cost, h, rebal = abs(h_new - h) * cost_bbl, h_new, True
        rows.append(dict(date=t, F=Ft, K=K, sigma=sigma, V=Vt, delta_hedge=g["delta_hedge"], gamma=g["gamma"],
                         vega=g["vega"], hedge_bbl=h, pnl_opt=pnl_opt, pnl_hdg=pnl_hdg, cost_hdg=cost,
                         rebalanced=rebal, missing=False))

    d = pd.DataFrame(rows)
    d.insert(1, "cycle_id", cycle.cycle_id)
    d.insert(2, "contract", c)
    d.insert(3, "leg", leg)
    d.insert(4, "variant", variant["id"])
    lr = np.log(F.loc[days]).diff().dropna()
    d.attrs.update(n_contracts=n, delta_achieved=delta_achieved, delta_target=target,
                   premium=float(row0.settle) * n * size, sigma_entry=smile0.vol(K),
                   sigma_realised=float(np.sqrt(252 / len(lr) * (lr ** 2).sum())) if len(lr) else np.nan,
                   cost_opt=variant["half_spread_vol"] * cfg["sizing"]["vega_target"],
                   open_int_entry=row0.get("open_int"), volume_entry=row0.get("volume"))
    return d


def _summary_row(cycle, leg, vid, d: pd.DataFrame) -> dict:
    a = d.attrs
    pnl_opt, pnl_hdg, cost_hdg = d.pnl_opt.sum(), d.pnl_hdg.sum(), d.cost_hdg.sum()
    return dict(cycle_id=cycle.cycle_id, contract=cycle.contract, leg=leg, variant=vid,
                entry_date=cycle.entry_date, expiry_date=cycle.expiry_date, K=d.K.iloc[0],
                delta_target=a["delta_target"], delta_achieved=a["delta_achieved"], n_contracts=a["n_contracts"],
                premium=a["premium"], pnl_opt=pnl_opt, pnl_hdg=pnl_hdg, cost_opt=a["cost_opt"], cost_hdg=cost_hdg,
                pnl_net=pnl_opt + pnl_hdg - a["cost_opt"] - cost_hdg, sigma_entry=a["sigma_entry"],
                sigma_realised=a["sigma_realised"], vrp=a["sigma_entry"] - a["sigma_realised"],
                missing_days=int(d.missing.sum()), open_int_entry=a["open_int_entry"],
                volume_entry=a["volume_entry"])


def run_backtest(m: Market, cfg: dict, variant_ids: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    variants = [v for v in cfg["variants"] if variant_ids is None or v["id"] in variant_ids]
    cycles = build_cycles(m, cfg["backtest"]["first_entry"], cfg["backtest"]["last_expiry"])
    cache = _SmileCache(m, cfg["smile"])
    daily, summary = [], []
    for _, cyc in cycles.iterrows():
        for leg in cfg["legs"]:
            for v in variants:
                try:
                    d = run_leg(m, cyc, leg, v, cfg, cache)
                except ValueError as e:
                    log.warning("%s %s %s skipped: %s", cyc.contract, leg, v["id"], e)
                    continue
                daily.append(d)
                summary.append(_summary_row(cyc, leg, v["id"], d))
    return pd.concat(daily, ignore_index=True), pd.DataFrame(summary)
