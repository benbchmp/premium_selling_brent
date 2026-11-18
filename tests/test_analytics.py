import numpy as np
import pandas as pd

from src.analytics import (add_combos, cycle_returns, directional_table, liquidity_table, metrics, metrics_by_regime,
                           metrics_table, regime_label, sensitivity_table, vrp_stats)

REGIMES = {"crisis_2022": ["2022-02-01", "2022-07-31"], "crisis_2026": ["2026-02-01", "2026-07-31"]}


def _summary():
    rows = []
    for variant in ["base", "unhedged"]:
        for i, d in enumerate(pd.date_range("2022-01-03", periods=6, freq="MS")):
            for leg, sgn in [("P25", 1.0), ("C25", -1.0), ("ATM", 1.0), ("P10", 1.0), ("C10", 1.0)]:
                rows.append(dict(cycle_id=i, contract=f"C{i}", leg=leg, variant=variant, entry_date=d,
                                 expiry_date=d + pd.Timedelta(days=28), K=80.0, delta_target=0.25,
                                 delta_achieved=0.25, n_contracts=1.0, premium=1000.0,
                                 pnl_opt=10.0 * (i + 1) * sgn, pnl_hdg=1.0, cost_opt=5.0, cost_hdg=1.0,
                                 pnl_net=10.0 * (i + 1) * sgn - 5.0 - (1.0 if leg == "C25" else 0.0),
                                 sigma_entry=0.4, sigma_realised=0.35, vrp=0.05 if i % 2 else -0.01,
                                 missing_days=0, open_int_entry=100.0 + i, volume_entry=10.0 + i))
    return pd.DataFrame(rows)


def test_metrics_known_series():
    m = metrics(pd.Series([100.0, -50.0, 100.0, -50.0]), vega_target=10000)
    s = pd.Series([100.0, -50.0, 100.0, -50.0])
    assert m["ann_return"] == 300
    assert m["worst"] == -50 and m["best"] == 100
    assert m["pct_positive"] == 0.5
    assert m["max_dd"] == 50
    assert np.isclose(m["sharpe"], s.mean() / s.std(ddof=1) * np.sqrt(12))
    assert m["n"] == 4
    assert m["sharpe_se"] > 0


def test_var_cvar():
    pnl = pd.Series(np.arange(1, 21) - 10.0)
    m = metrics(pnl, 10000)
    q = np.quantile(pnl, 0.05)
    assert np.isclose(m["var95"], -q)
    assert np.isclose(m["cvar95"], -pnl[pnl <= q].mean())
    assert m["cvar95"] >= m["var95"]


def test_combos_sum():
    s = _summary()
    c = add_combos(s)
    for variant in ["base", "unhedged"]:
        for cyc in range(6):
            sel = c[(c.variant == variant) & (c.cycle_id == cyc)].set_index("leg")
            assert np.isclose(sel.loc["STR25", "pnl_net"], sel.loc["P25", "pnl_net"] + sel.loc["C25", "pnl_net"])
            assert np.isclose(sel.loc["STR10", "premium"], 2000.0)
    assert len(c) == len(s) + 2 * 6 * 2


def test_regime_label():
    assert regime_label(pd.Timestamp("2022-03-15"), REGIMES) == "crisis_2022"
    assert regime_label(pd.Timestamp("2023-06-01"), REGIMES) == "calm"


def test_tables_shapes():
    s = add_combos(_summary())
    mt = metrics_table(s, "base")
    assert set(mt["leg"]) == {"P25", "C25", "ATM", "P10", "C10", "STR25", "STR10"}
    assert "sharpe" in mt.columns
    br = metrics_by_regime(s, REGIMES)
    assert {"variant", "regime", "leg", "n"} <= set(br.columns)
    assert br.loc[br.regime == "crisis_2022", "n"].gt(0).all()
    st = sensitivity_table(s)
    assert set(st.columns) == {"base", "unhedged"}
    v = vrp_stats(s)
    assert np.isclose(v.loc["ATM", "pct_positive"], 0.5)
    lq = liquidity_table(s)
    assert {"open_int_median", "open_int_p10", "volume_median", "volume_p10"} <= set(lq.columns)


def test_sharpe_diff_bootstrap():
    from src.analytics import sharpe_diff_bootstrap
    rng = np.random.default_rng(1)
    rows = []
    noise = rng.normal(0, 1, 60)
    for i, d in enumerate(pd.date_range("2020-01-01", periods=60, freq="MS")):
        rows.append(dict(variant="base", leg="GOOD", entry_date=d, pnl_net=2.0 + noise[i]))
        rows.append(dict(variant="base", leg="BAD", entry_date=d, pnl_net=-2.0 + noise[i]))
    s = pd.DataFrame(rows)
    out = sharpe_diff_bootstrap(s, "base", n_boot=500, seed=0)
    assert len(out) == 1
    r = out.iloc[0]
    a, b = (s[s.leg == r.leg_a].pnl_net, s[s.leg == r.leg_b].pnl_net)
    sr = lambda x: x.mean() / x.std(ddof=1) * np.sqrt(12)
    assert np.isclose(r["diff"], sr(a) - sr(b))
    assert r.se > 0
    # GOOD clearly beats BAD: the order almost never flips
    assert abs(r["diff"]) > 1 and r.p_flip < 0.01
    # reproducible with the same seed
    assert sharpe_diff_bootstrap(s, "base", n_boot=500, seed=0).equals(out)


def test_directional_table():
    s = _summary()
    ret = pd.Series([0.05, -0.04, 0.03, -0.02, 0.06, -0.05], index=range(6))
    s.loc[(s["variant"] == "unhedged") & (s["leg"] == "ATM"), "pnl_net"] = (-1000 * ret).to_numpy().tolist() * 1
    r = directional_table(s, ret).set_index("leg")
    assert np.isclose(r.loc["ATM", "corr_unh"], -1.0)
    assert np.isclose(r.loc["ATM", "slope_unh"], -10.0)
    assert r.loc["ATM", "unh_up"] < 0 < r.loc["ATM", "unh_down"]
    assert r.loc["ATM", "n_up"] == 3 and r.loc["ATM", "n_down"] == 3


def test_cycle_returns():
    d = pd.DataFrame({"date": pd.date_range("2022-01-03", periods=4), "cycle_id": [0, 0, 1, 1],
                      "leg": "ATM", "variant": "base", "F": [100.0, 110.0, 50.0, 40.0]})
    r = cycle_returns(d)
    assert np.isclose(r[0], np.log(1.1)) and np.isclose(r[1], np.log(0.8))
