import math

import numpy as np
import pytest

from src.pricing import (bachelier_price, black76_greeks, black76_implied_vol, black76_price,
                         normal_vol_from_black, strike_from_delta)


def test_atm_call_reference():
    assert black76_price(80, 80, 1 / 12, 0.35, 0.0, "C") == pytest.approx(3.2232410068, abs=1e-9)


def test_reference_values():
    assert black76_price(80, 75, 0.1, 0.35, 0.04, "C") == pytest.approx(6.4590847121, abs=1e-9)
    assert black76_price(80, 75, 0.1, 0.35, 0.04, "P") == pytest.approx(1.4790447654, abs=1e-9)
    g = black76_greeks(80, 75, 0.1, 0.35, 0.04, "C")
    assert g["vega"] == pytest.approx(8.1987855185, abs=1e-8)
    assert g["gamma"] == pytest.approx(0.0366017211, abs=1e-9)


def test_put_call_parity():
    F, K, T, s, r = 80, 75, 0.1, 0.35, 0.04
    c, p = black76_price(F, K, T, s, r, "C"), black76_price(F, K, T, s, r, "P")
    assert c - p == pytest.approx(math.exp(-r * T) * (F - K), abs=1e-10)


def test_hedge_delta_is_discounted_forward_delta():
    g = black76_greeks(80, 75, 0.1, 0.35, 0.04, "P")
    assert g["delta_hedge"] == pytest.approx(math.exp(-0.004) * g["delta_fwd"], abs=1e-12)
    assert -1 < g["delta_fwd"] < 0


@pytest.mark.parametrize("delta,cp,K", [(0.25, "C", 86.0801), (0.10, "C", 91.5252),
                                        (-0.25, "P", 75.1122), (-0.10, "P", 70.6436)])
def test_strike_table(delta, cp, K):
    assert strike_from_delta(delta, 80, 1 / 12, 0.35, cp) == pytest.approx(K, abs=1e-3)


@pytest.mark.parametrize("delta,cp", [(0.10, "C"), (0.15, "C"), (0.25, "C"),
                                      (-0.10, "P"), (-0.15, "P"), (-0.25, "P")])
def test_delta_strike_roundtrip(delta, cp):
    K = strike_from_delta(delta, 80, 1 / 12, 0.35, cp)
    assert black76_greeks(80, K, 1 / 12, 0.35, 0.04, cp)["delta_fwd"] == pytest.approx(delta, abs=1e-8)


@pytest.mark.parametrize("sigma", [0.1, 0.35, 1.2])
@pytest.mark.parametrize("cp,K", [("C", 90), ("P", 70), ("C", 80)])
def test_implied_vol_roundtrip(sigma, cp, K):
    p = black76_price(80, K, 30 / 365, sigma, 0.04, cp)
    assert black76_implied_vol(p, 80, K, 30 / 365, 0.04, cp) == pytest.approx(sigma, abs=1e-8)


def test_implied_vol_below_intrinsic_is_nan():
    disc_intr = math.exp(-0.04 * 0.1) * 10
    assert np.isnan(black76_implied_vol(disc_intr - 0.01, 80, 70, 0.1, 0.04, "C"))
    assert np.isnan(black76_implied_vol(0.0, 80, 90, 0.1, 0.04, "C"))


def test_vega_matches_bump():
    a = (black76_price(80, 85, 0.1, 0.35 + 1e-4, 0.04, "C") - black76_price(80, 85, 0.1, 0.35 - 1e-4, 0.04, "C")) / 2e-4
    assert black76_greeks(80, 85, 0.1, 0.35, 0.04, "C")["vega"] == pytest.approx(a, rel=1e-6)


@pytest.mark.parametrize("cp,K", [("C", 90), ("P", 70), ("C", 80)])
def test_bachelier_matches_black_price(cp, K):
    sn = normal_vol_from_black(80, K, 30 / 365, 0.35, 0.04, cp)
    assert bachelier_price(80, K, 30 / 365, sn, 0.04, cp) == pytest.approx(black76_price(80, K, 30 / 365, 0.35, 0.04, cp), abs=1e-8)


def test_normal_vol_atm_approximation():
    assert normal_vol_from_black(80, 80, 30 / 365, 0.35, 0.04, "C") == pytest.approx(0.35 * 80, rel=0.01)


def test_implied_vol_vec_matches_scalar():
    from src.pricing import black76_implied_vol_vec
    K = np.array([60.0, 70, 80, 90, 120, 85])
    cp = np.array(["P", "P", "C", "C", "C", "P"])
    sig = np.array([0.5, 0.4, 0.35, 0.3, 1.2, 0.33])
    p = np.array([black76_price(80, k, 30 / 365, s, 0.04, c) for k, s, c in zip(K, sig, cp)])
    p[-1] = 0.0                                                     # not above intrinsic -> NaN
    v = black76_implied_vol_vec(p, 80, K, 30 / 365, 0.04, cp)
    assert np.allclose(v[:-1], sig[:-1], atol=1e-10) and np.isnan(v[-1])
