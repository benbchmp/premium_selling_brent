"""Monthly cycle calendar (named cycles.py: `calendar` would shadow the stdlib module)."""
import pandas as pd

from src.data_loader import Market


def build_cycles(m: Market, first_entry: str, last_expiry: str) -> pd.DataFrame:
    """One row per contract sold: entry = first futures settle strictly after the previous option expiry."""
    exp = m.expiries.sort_values("opt_expiry")
    rows = []
    for (prev_c, prev), (c, e) in zip(exp.opt_expiry.items(), list(exp.opt_expiry.items())[1:]):
        if c not in m.futures.columns:
            continue
        f = m.futures[c].dropna()
        after = f.index[(f.index > prev) & (f.index <= e)]
        if len(after) == 0:
            continue
        entry = after[0]
        if entry >= pd.Timestamp(first_entry) and e <= pd.Timestamp(last_expiry):
            rows.append({"contract": c, "entry_date": entry, "expiry_date": e, "prev_expiry": prev})
    out = pd.DataFrame(rows, columns=["contract", "entry_date", "expiry_date", "prev_expiry"])
    out.insert(0, "cycle_id", range(len(out)))
    return out
