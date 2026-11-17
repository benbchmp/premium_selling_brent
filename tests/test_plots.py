import pytest

from src import plots
from src.backtest import run_backtest
from src.data_loader import load_market
from src.synthetic import make_synthetic
from tests.conftest import synth_cfg


def test_all_figures_written(tmp_path_factory, cfg):
    d = tmp_path_factory.mktemp("p")
    make_synthetic(dict(cfg["synthetic"], n_cycles=12), seed=1, out_dir=str(d))
    c = synth_cfg(cfg, d)
    c["backtest"]["first_entry"], c["backtest"]["last_expiry"] = "1900-01-01", "2100-01-01"
    m = load_market(c)
    _, s = run_backtest(m, c, ["base", "weekly", "unhedged"])
    out = d / "figs"
    vt = c["sizing"]["vega_target"]
    reg = {"fake_crisis": [str(s.entry_date.iloc[3].date()), str(s.entry_date.iloc[6].date())]}
    calls = [
        lambda p: plots.plot_cum_pnl(s, "base", p, vt),
        lambda p: plots.plot_cum_pnl(s, "unhedged", p, vt),
        lambda p: plots.plot_decomposition(s, p),
        lambda p: plots.plot_vol_vrp(s, reg, p),
        lambda p: plots.plot_pnl_hist(s, p),
        lambda p: plots.plot_sharpe_worst(s, p, vega_target=vt),
        lambda p: plots.plot_sensitivity_heatmap(s, p, vt),
        lambda p: plots.plot_regimes(s, reg, p),
        lambda p: plots.plot_smile_day(m, s.contract.iloc[0], s.entry_date.iloc[0], p, c),
    ]
    for i, f in enumerate(calls):
        p = out / f"f{i}.png"
        f(p)
        assert p.exists() and p.stat().st_size > 5000, i
