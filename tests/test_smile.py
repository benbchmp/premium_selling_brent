from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.pricing import black76_greeks, black76_implied_vol, black76_price
from src.smile import Smile

F, T, R = 80.0, 30 / 365, 0.04
KW = dict(min_price=0.02, vol_min=0.01, vol_max=5.0)
ROOT = Path(__file__).resolve().parent.parent


def true_vol(K):
    x = np.log(K / F)
    return 0.35 + 0.1 * x ** 2 - 0.05 * x


def make_quotes(strikes=range(40, 141)):
    rows = []
    for K in strikes:
        for cp in ("C", "P"):
            rows.append({"strike": float(K), "cp": cp, "settle": float(black76_price(F, K, T, true_vol(K), R, cp))})
    return pd.DataFrame(rows)


def test_passes_through_points():
    q = make_quotes()
    s = Smile.from_quotes(q, F, T, R, **KW)
    for K, v in zip(s.strikes, s.vols):
        cp = "P" if K <= F else "C"
        p = q[(q.strike == K) & (q.cp == cp)].settle.iloc[0]
        assert s.vol(K) == pytest.approx(black76_implied_vol(p, F, K, T, R, cp), abs=1e-10)


def test_uses_otm_side_only():
    q = make_quotes()
    q.loc[(q.strike == 70) & (q.cp == "C"), "settle"] = 50.0
    s = Smile.from_quotes(q, F, T, R, **KW)
    assert s.vol(70) == pytest.approx(true_vol(70), abs=1e-6)


def test_filters_min_price():
    q = make_quotes()
    s = Smile.from_quotes(q, F, T, R, **KW)
    cheap = q[((q.cp == "P") & (q.strike <= F) | (q.cp == "C") & (q.strike > F)) & (q.settle < 0.02)].strike
    assert len(cheap) > 0 and not set(cheap) & set(s.strikes)


def test_flat_extrapolation():
    s = Smile.from_quotes(make_quotes(), F, T, R, **KW)
    assert s.vol(10) == s.vols[0] and s.vol(500) == s.vols[-1]


@pytest.mark.parametrize("target", [0.10, 0.15, 0.25, -0.10, -0.15, -0.25])
def test_strike_for_delta_hits_target(target):
    s = Smile.from_quotes(make_quotes(), F, T, R, **KW)
    K = s.strike_for_delta(target)
    cp = "C" if target > 0 else "P"
    assert black76_greeks(F, K, T, s.vol(K), R, cp)["delta_fwd"] == pytest.approx(target, abs=1e-8)


def test_recovers_generating_smile():
    s = Smile.from_quotes(make_quotes(), F, T, R, **KW)
    for K in s.strikes:
        assert s.vol(K) == pytest.approx(true_vol(K), abs=1e-6)


def test_quad_method_flat_beyond_points():
    s = Smile.from_quotes(make_quotes(), F, T, R, method="quad", **KW)
    assert s.vol(1) == pytest.approx(s.vol(s.strikes[0]), abs=1e-12)
    assert s.vol(80) == pytest.approx(true_vol(80), abs=5e-3)


def test_too_few_points_raises():
    q = make_quotes(strikes=[79, 81])
    with pytest.raises(ValueError):
        Smile.from_quotes(q, F, T, R, **KW)


@pytest.mark.real
def test_real_2022_03_08_matches_ovdv():
    path = ROOT / "data/raw/options/COK22.csv"
    if not path.exists():
        pytest.skip("real data absent")
    d = pd.read_csv(path)
    q = d[(d.date == "2022-03-08")].dropna(subset=["settle"])
    rates = pd.read_csv(ROOT / "data/raw/bbg_20261109/rates.csv", index_col="date")["RATE_1M_USED"] / 100
    s = Smile.from_quotes(q, 127.98, 20 / 365, rates["2022-03-08"], **KW)
    assert 0.86 <= s.vol(127.98) <= 0.92
    assert 1.00 <= s.vol(s.strike_for_delta(0.25)) <= 1.08
    assert 1.10 <= s.vol(s.strike_for_delta(0.10)) <= 1.18
    assert 0.74 <= s.vol(s.strike_for_delta(-0.25)) <= 0.82
