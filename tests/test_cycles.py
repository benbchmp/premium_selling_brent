from pathlib import Path

import pandas as pd
import pytest

from src.config import load_config
from src.cycles import build_cycles
from src.data_loader import Market, load_market

ROOT = Path(__file__).resolve().parent.parent
HAS_REAL = (ROOT / "data/raw/options/_expiries_bbg.csv").exists()


@pytest.mark.real
def test_real_cycles():
    if not HAS_REAL:
        pytest.skip("real data absent")
    c = build_cycles(load_market(load_config()), "2020-11-01", "2026-10-31")
    assert len(c) == 71
    assert (c.iloc[0].contract, str(c.iloc[0].entry_date.date())) == ("COG2021", "2020-11-26")
    r = c.set_index("contract").loc["COK2022"]
    assert str(r.entry_date.date()) == "2022-02-24" and str(r.expiry_date.date()) == "2022-03-28"
    assert (c.entry_date > c.prev_expiry).all() and c.entry_date.is_monotonic_increasing
    assert ((c.expiry_date - c.entry_date).dt.days.between(20, 40)).all()
    assert list(c.cycle_id) == list(range(71))


def _toy_market():
    days = pd.bdate_range("2021-01-04", "2021-03-31")
    days = days.drop(pd.Timestamp("2021-01-27"))             # holiday right after the first expiry
    fut = pd.DataFrame({"COH2021": 50.0, "COJ2021": 51.0, "COK2021": 52.0}, index=days)
    exp = pd.DataFrame({"opt_expiry": pd.to_datetime(["2021-01-26", "2021-02-23", "2021-03-26"]),
                        "exercise": "American"}, index=["COH2021", "COJ2021", "COK2021"])
    return Market(fut, pd.Series(0.01, index=days), exp, pd.DataFrame(columns=["date", "contract", "cp", "strike", "settle"]))


def test_entry_skips_holiday():
    c = build_cycles(_toy_market(), "2021-01-01", "2021-12-31")
    assert list(c.contract) == ["COJ2021", "COK2021"]                 # first contract has no previous expiry
    assert c.iloc[0].entry_date == pd.Timestamp("2021-01-28")
    assert c.iloc[1].entry_date == pd.Timestamp("2021-02-24")
