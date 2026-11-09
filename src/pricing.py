"""Black-76 (lognormal) and Bachelier (normal) pricing for options on futures.

Conventions: cp in {"C", "P"}; T in years (calendar days / 365); r continuous rate (decimal);
sigma lognormal vol (decimal); sigma_n normal vol in $/bbl per sqrt(year).
Greeks: delta_fwd = undiscounted (quotation) delta; delta_hedge = discounted delta, i.e. futures
per option; vega per 1.00 of vol.
"""
import math

import numpy as np
from scipy.optimize import brentq
from scipy.stats import norm


def _sign(cp: str) -> int:
    if cp not in ("C", "P"):
        raise ValueError(f"cp must be 'C' or 'P', got {cp!r}")
    return 1 if cp == "C" else -1


def _d1(F, K, T, sigma):
    return (np.log(F / K) + 0.5 * sigma ** 2 * T) / (sigma * np.sqrt(T))


def black76_price(F, K, T, sigma, r, cp):
    w = _sign(cp)
    d1 = _d1(F, K, T, sigma)
    d2 = d1 - sigma * np.sqrt(T)
    return np.exp(-r * T) * w * (F * norm.cdf(w * d1) - K * norm.cdf(w * d2))


def black76_greeks(F, K, T, sigma, r, cp) -> dict:
    w = _sign(cp)
    D = np.exp(-r * T)
    d1 = _d1(F, K, T, sigma)
    delta_fwd = norm.cdf(d1) - (w == -1)
    return {
        "delta_fwd": delta_fwd,
        "delta_hedge": D * delta_fwd,
        "gamma": D * norm.pdf(d1) / (F * sigma * np.sqrt(T)),
        "vega": D * F * norm.pdf(d1) * np.sqrt(T),
    }


def black76_implied_vol(price, F, K, T, r, cp, lo: float = 1e-4, hi: float = 10.0) -> float:
    """Implied lognormal vol; NaN when the price is not above discounted intrinsic or not bracketed."""
    w = _sign(cp)
    intrinsic = math.exp(-r * T) * max(w * (F - K), 0.0)
    if not np.isfinite(price) or price <= intrinsic + 1e-12:
        return float("nan")
    f = lambda s: black76_price(F, K, T, s, r, cp) - price
    if f(lo) * f(hi) > 0:
        return float("nan")
    return brentq(f, lo, hi, xtol=1e-14, rtol=1e-14, maxiter=200)


def black76_implied_vol_vec(prices, F, K, T, r, cp, lo: float = 1e-4, hi: float = 10.0, n_iter: int = 64):
    """Vectorised implied vol by bisection (price is increasing in vol); NaN outside (intrinsic, price(hi)]."""
    prices, K, cp = np.asarray(prices, float), np.asarray(K, float), np.asarray(cp)
    w = np.where(cp == "C", 1.0, -1.0)
    D = np.exp(-r * T)
    intrinsic = D * np.maximum(w * (F - K), 0.0)

    def px(s):
        d1 = (np.log(F / K) + 0.5 * s ** 2 * T) / (s * np.sqrt(T))
        d2 = d1 - s * np.sqrt(T)
        return D * w * (F * norm.cdf(w * d1) - K * norm.cdf(w * d2))

    a, b = np.full(K.shape, lo), np.full(K.shape, hi)
    ok = np.isfinite(prices) & (prices > intrinsic + 1e-12) & (prices <= px(b)) & (prices >= px(a))
    for _ in range(n_iter):
        m = 0.5 * (a + b)
        up = px(m) > prices
        b = np.where(up, m, b)
        a = np.where(up, a, m)
    return np.where(ok, 0.5 * (a + b), np.nan)


def strike_from_delta(delta, F, T, sigma, cp):
    """Strike giving a forward (undiscounted) Black-76 delta at a fixed vol (closed form)."""
    w = _sign(cp)
    q = delta if w == 1 else 1.0 + delta
    return F * np.exp(-sigma * np.sqrt(T) * norm.ppf(q) + 0.5 * sigma ** 2 * T)


def bachelier_price(F, K, T, sigma_n, r, cp):
    w = _sign(cp)
    sd = sigma_n * np.sqrt(T)
    d = (F - K) / sd
    return np.exp(-r * T) * (w * (F - K) * norm.cdf(w * d) + sd * norm.pdf(d))


def bachelier_greeks(F, K, T, sigma_n, r, cp) -> dict:
    w = _sign(cp)
    D = np.exp(-r * T)
    sd = sigma_n * np.sqrt(T)
    d = (F - K) / sd
    delta_fwd = norm.cdf(d) - (w == -1)
    return {
        "delta_fwd": delta_fwd,
        "delta_hedge": D * delta_fwd,
        "gamma": D * norm.pdf(d) / sd,
        "vega": D * np.sqrt(T) * norm.pdf(d),
    }


def normal_vol_from_black(F, K, T, sigma, r, cp) -> float:
    """Normal vol giving the same price as Black-76 at (F, K, T, sigma)."""
    target = black76_price(F, K, T, sigma, r, cp)
    f = lambda sn: bachelier_price(F, K, T, sn, r, cp) - target
    return brentq(f, 1e-6 * F, 20.0 * F * max(sigma, 1e-3), xtol=1e-14, rtol=1e-14, maxiter=200)
