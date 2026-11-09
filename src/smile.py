"""Implied-vol smile of one contract on one day, built from listed OTM settlements."""
import numpy as np
import pandas as pd
from scipy.optimize import brentq

from src.pricing import black76_greeks, black76_implied_vol_vec


class Smile:
    """sigma(K) by interpolation in x = ln(K/F) over the kept OTM points; flat beyond them."""

    def __init__(self, strikes, vols, F, T, r, method="linear"):
        if method not in ("linear", "quad"):
            raise ValueError(f"unknown smile method {method!r}")
        self.strikes = np.asarray(strikes, dtype=float)
        self.vols = np.asarray(vols, dtype=float)
        self.F, self.T, self.r, self.method = float(F), float(T), float(r), method
        self._x = np.log(self.strikes / self.F)
        self._coef = np.polyfit(self._x, self.vols, 2) if method == "quad" else None

    @classmethod
    def from_quotes(cls, quotes: pd.DataFrame, F: float, T: float, r: float, min_price: float,
                    vol_min: float, vol_max: float, method: str = "linear") -> "Smile":
        q = quotes[["strike", "cp", "settle"]].dropna()
        otm = q[((q.cp == "P") & (q.strike <= F)) | ((q.cp == "C") & (q.strike > F))]
        otm = otm[otm.settle >= min_price].sort_values("strike")
        v = black76_implied_vol_vec(otm.settle.to_numpy(), F, otm.strike.to_numpy(), T, r, otm.cp.to_numpy())
        keep = np.isfinite(v) & (v >= vol_min) & (v <= vol_max)
        ks, vs = otm.strike.to_numpy()[keep], v[keep]
        if len(ks) < 3:
            raise ValueError(f"only {len(ks)} usable OTM quotes (F={F:.2f}, T={T:.4f})")
        return cls(ks, vs, F, T, r, method)

    def vol(self, K: float) -> float:
        x = np.log(K / self.F)
        if self.method == "linear":
            return float(np.interp(x, self._x, self.vols))
        return float(np.polyval(self._coef, np.clip(x, self._x[0], self._x[-1])))

    def strike_for_delta(self, target: float) -> float:
        """Strike whose forward Black-76 delta, at its own smile vol, equals target (>0 call, <0 put)."""
        cp = "C" if target > 0 else "P"
        f = lambda K: black76_greeks(self.F, K, self.T, self.vol(K), self.r, cp)["delta_fwd"] - target
        return brentq(f, self.F * 1e-3, self.F * 1e3, xtol=1e-12, rtol=1e-14, maxiter=500)
