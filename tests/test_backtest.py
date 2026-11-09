import copy
import logging

import numpy as np
import pandas as pd
import pytest

from src.backtest import run_backtest, run_leg
from src.cycles import build_cycles
from src.data_loader import load_market
from src.synthetic import make_synthetic
from tests.conftest import synth_cfg

ZERO_COST = {"id": "zero", "hedge": "daily", "half_spread_vol": 0.0, "fut_cost_mult": 0,
             "smile": "linear", "hedge_model": "black76"}


def market(tmp_path_factory, cfg, seed=1, **over):
    d = tmp_path_factory.mktemp("m")
    make_synthetic(dict(cfg["synthetic"], **over), seed=seed, out_dir=str(d))
    c = synth_cfg(cfg, d)
    c["backtest"]["first_entry"], c["backtest"]["last_expiry"] = "1900-01-01", "2100-01-01"
    return c, load_market(c)


def with_variants(c, *variants):
    c = copy.deepcopy(c)
    c["variants"] = list(variants)
    return c


@pytest.fixture(scope="module")
def small(tmp_path_factory, cfg):
    return market(tmp_path_factory, cfg, n_cycles=12)


@pytest.fixture(scope="module")
def small_runs(small):
    c, m = small
    return run_backtest(m, c, ["base", "unhedged"])


def variant(c, vid):
    return next(v for v in c["variants"] if v["id"] == vid)


def test_strike_selection_delta(small, small_runs):
    c, m = small
    _, s = small_runs
    b = s[s.variant == "base"]
    wings = b[b.leg != "ATM"]
    err = (wings.delta_achieved - wings.delta_target).abs()
    assert err.max() < 0.04 and err.median() < 0.015
    atm = b[b.leg == "ATM"]
    F0 = [m.futures.loc[t, k] for t, k in zip(atm.entry_date, atm.contract)]
    assert np.all(np.abs(atm.K - F0) <= 0.5)


def test_summary_shape(small, small_runs):
    c, m = small
    d, s = small_runs
    assert len(s) == 12 * 7 * 2 and s.pnl_net.notna().all()
    assert {"date", "hedge_bbl", "pnl_opt", "pnl_hdg", "cost_hdg", "missing"} <= set(d.columns)


def test_unhedged_pnl_identity(small, small_runs):
    c, m = small
    d, s = small_runs
    u = s[s.variant == "unhedged"]
    for _, r in u.iterrows():
        FT = m.futures.loc[r.expiry_date, r.contract]
        intr = max(FT - r.K, 0) if r.leg[0] in "CA" else max(r.K - FT, 0)
        assert r.pnl_opt == pytest.approx(r.premium - r.n_contracts * 1000 * intr, abs=1e-6)
        assert r.pnl_hdg == 0 and r.cost_hdg == 0


def test_costs(small, small_runs):
    c, m = small
    d, s = small_runs
    b = s[s.variant == "base"]
    assert np.allclose(b.cost_opt, 0.75 * 10_000)
    dd = d[d.variant == "base"]
    for (cyc, leg), g in dd.groupby(["cycle_id", "leg"]):
        h = g.hedge_bbl.to_numpy()
        traded = np.abs(np.diff(np.concatenate([[0.0], h[:-1]]))).sum()   # last row = closing at expiry, free
        assert g.cost_hdg.sum() == pytest.approx(traded * 0.007, rel=1e-9)


def test_pnl_net_definition(small_runs):
    _, s = small_runs
    assert np.allclose(s.pnl_net, s.pnl_opt + s.pnl_hdg - s.cost_opt - s.cost_hdg)


def test_zero_vrp_hedged_mean_zero(tmp_path_factory, cfg):
    c, m = market(tmp_path_factory, cfg, vrp=0.0)
    _, s = run_backtest(m, with_variants(c, ZERO_COST))
    p = s[s.leg == "ATM"].pnl_net
    assert abs(p.mean()) < 3 * p.std() / np.sqrt(len(p))


def test_positive_vrp_matches_vega(tmp_path_factory, cfg):
    c, m = market(tmp_path_factory, cfg, vrp=0.03)
    _, s = run_backtest(m, with_variants(c, ZERO_COST))
    p = s[s.leg == "ATM"].pnl_net
    assert abs(p.mean() - 30_000) < 3 * p.std() / np.sqrt(len(p))


def test_jumps_negative_skew(tmp_path_factory, cfg):
    c, m = market(tmp_path_factory, cfg, jump_prob=0.01)
    _, s = run_backtest(m, with_variants(c, ZERO_COST))
    for leg in ("P10", "C10"):
        assert s[s.leg == leg].pnl_net.skew() < -1


def _one(m, c, leg="P25", vid="unhedged", k=3):
    cyc = build_cycles(m, "1900-01-01", "2100-01-01").iloc[k]
    return cyc, run_leg(m, cyc, leg, variant(c, vid), c)


def test_missing_settle_carried(small):
    c, m = small
    cyc, base = _one(m, c)
    K = base.K.iloc[0]
    days = base.date.iloc[5:7].tolist()
    m2 = copy.deepcopy(m)
    o = m2.options
    o.loc[(o.contract == cyc.contract) & (o.cp == "P") & (o.strike == K) & o.date.isin(days), "settle"] = np.nan
    _, gap = _one(m2, c)
    assert gap.set_index("date").loc[days, "missing"].all()
    assert gap.pnl_opt.sum() == pytest.approx(base.pnl_opt.sum(), abs=1e-6)


def test_expiry_uses_intrinsic(small):
    c, m = small
    cyc, base = _one(m, c, vid="base")
    m2 = copy.deepcopy(m)
    o = m2.options
    o.loc[(o.contract == cyc.contract) & (o.strike == base.K.iloc[0]) & (o.date == cyc.expiry_date), "settle"] = 999.0
    _, new = _one(m2, c, vid="base")
    assert new.pnl_opt.sum() == pytest.approx(base.pnl_opt.sum(), abs=1e-9)


def test_deep_itm_hedge_no_nan(small):
    c, m = small
    cyc = build_cycles(m, "1900-01-01", "2100-01-01").iloc[3]
    m2 = copy.deepcopy(m)
    live = m2.futures.index[(m2.futures.index > cyc.entry_date + pd.Timedelta(days=10))]
    m2.futures.loc[live, cyc.contract] *= 1.4
    d = run_leg(m2, cyc, "C25", variant(c, "base"), c)
    assert np.isfinite(d.delta_hedge).all() and (d.delta_hedge.abs() <= 1).all()


def test_far_target_warns(small, caplog):
    c, m = small
    cyc = build_cycles(m, "1900-01-01", "2100-01-01").iloc[3]
    F0 = m.futures.loc[cyc.entry_date, cyc.contract]
    m2 = copy.deepcopy(m)
    o = m2.options
    m2.options = o[~((o.contract == cyc.contract) & (o.cp == "P") & (o.strike < 0.97 * F0) & (o.strike > 0.6 * F0))]
    with caplog.at_level(logging.WARNING):
        d = run_leg(m2, cyc, "P10", variant(c, "base"), c)
    assert "delta" in caplog.text
    assert d.K.iloc[0] >= 0.97 * F0 or d.K.iloc[0] <= 0.6 * F0
