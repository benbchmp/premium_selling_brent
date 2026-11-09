import numpy as np
import pandas as pd

from src.backtest import run_backtest
from src.data_loader import load_market
from src.synthetic import make_synthetic
from tests.conftest import synth_cfg


def test_future_data_does_not_change_past_decisions(tmp_path, cfg):
    make_synthetic(dict(cfg["synthetic"], n_cycles=10), seed=3, out_dir=str(tmp_path))
    c = synth_cfg(cfg, tmp_path)
    c["backtest"]["first_entry"], c["backtest"]["last_expiry"] = "1900-01-01", "2100-01-01"
    c["legs"] = {k: c["legs"][k] for k in ("ATM", "P25", "C10")}
    m = load_market(c)
    d0, s0 = run_backtest(m, c, ["base"])
    t_star = s0[s0.cycle_id == 5].entry_date.iloc[0] + pd.Timedelta(days=7)

    rng = np.random.default_rng(0)
    m2 = load_market(c)
    fut_after = m2.futures.index > t_star
    m2.futures.loc[fut_after] = m2.futures.loc[fut_after].mul(rng.uniform(0.5, 1.5, (fut_after.sum(), m2.futures.shape[1])))
    o = m2.options
    late = o.date > t_star
    o.loc[late, "settle"] = o.loc[late, "settle"] * rng.uniform(0.5, 1.5, late.sum())
    d1, s1 = run_backtest(m2, c, ["base"])

    key = ["cycle_id", "leg"]
    a = s0[s0.entry_date <= t_star].set_index(key)
    b = s1[s1.entry_date <= t_star].set_index(key)
    assert len(a) > 0 and a.index.equals(b.index)
    for col in ("K", "n_contracts", "premium"):
        assert np.allclose(a[col], b[col], atol=1e-9)
    e0 = d0[d0.date <= t_star].set_index(["cycle_id", "leg", "date"])
    e1 = d1[d1.date <= t_star].set_index(["cycle_id", "leg", "date"])
    assert e0.index.equals(e1.index)
    for col in ("hedge_bbl", "pnl_opt", "pnl_hdg"):
        assert np.allclose(e0[col].fillna(0), e1[col].fillna(0), atol=1e-9)
