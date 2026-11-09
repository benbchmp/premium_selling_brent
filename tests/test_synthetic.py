import numpy as np
import pandas as pd
import pytest

from src.cycles import build_cycles
from src.data_loader import load_market
from src.smile import Smile
from src.synthetic import make_synthetic
from tests.conftest import synth_cfg


@pytest.fixture(scope="module")
def synth(tmp_path_factory, cfg):
    d = tmp_path_factory.mktemp("synth")
    p = dict(cfg["synthetic"], n_cycles=120)
    make_synthetic(p, seed=1, out_dir=str(d))
    c = synth_cfg(cfg, d)
    return c, load_market(c)


def test_synthetic_loads(synth):
    c, m = synth
    cyc = build_cycles(m, "1900-01-01", "2100-01-01")
    assert len(cyc) == 120
    assert m.options.contract.isin(m.expiries.index).all()
    assert m.futures.columns.isin(m.expiries.index).all()


def test_synthetic_file_names_two_digit(synth, tmp_path):
    c, _ = synth
    from pathlib import Path
    names = [p.stem for p in Path(c["paths"]["options_dir"]).glob("CO*.csv")]
    assert all(n[-2:].isdigit() for n in names)


def test_synthetic_realised_vol(synth):
    _, m = synth
    r = np.log(m.futures).diff().stack().dropna()       # same-contract daily log returns
    assert np.sqrt(252 * (r ** 2).mean()) == pytest.approx(0.30, abs=0.02)


def test_synthetic_smile_recovered(synth):
    c, m = synth
    cyc = build_cycles(m, "1900-01-01", "2100-01-01").iloc[10]
    t = cyc.entry_date
    F = m.futures.loc[t, cyc.contract]
    q = m.options[(m.options.contract == cyc.contract) & (m.options.date == t)]
    s = Smile.from_quotes(q, F, (cyc.expiry_date - t).days / 365, m.rates[t], 0.02, 0.01, 5.0)
    assert s.vol(F) == pytest.approx(0.33, abs=0.002)
