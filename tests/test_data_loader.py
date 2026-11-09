from pathlib import Path

import pandas as pd
import pytest

from src.config import load_config
from src.data_loader import canonical, load_market, quality_report

ROOT = Path(__file__).resolve().parent.parent
HAS_REAL = (ROOT / "data/raw/options/_expiries_bbg.csv").exists()


def test_canonical():
    assert canonical("COF6") == canonical("COF26") == canonical("COF2026") == "COF2026"
    assert canonical("COK22") == "COK2022"
    assert canonical("COG1") == "COG2021"
    assert canonical("COM6", single_digit_decade=2010) == "COM2016"


def test_canonical_rejects_garbage():
    with pytest.raises(ValueError):
        canonical("XYZ")


@pytest.fixture(scope="module")
def real():
    if not HAS_REAL:
        pytest.skip("real data absent")
    return load_market(load_config())


@pytest.mark.real
def test_load_real(real):
    m = real
    assert m.futures.columns.is_unique and all(c[-4:].isdigit() for c in m.futures.columns)
    assert "COF2026" in m.futures.columns
    assert m.futures.loc["2025-10-29", "COF2026"] == pytest.approx(64.32, abs=0.01)
    assert m.futures.index.max() == pd.Timestamp("2026-11-06")
    assert 0 < m.rates.max() < 0.2
    assert m.expiries.loc["COK2022", "opt_expiry"] == pd.Timestamp("2022-03-28")
    assert m.expiries.loc["COK2022", "source"] == "bbg_option"
    assert m.expiries.loc["COF2021", "source"] == "expiries_csv"           # no option file, still a cycle bound
    assert m.expiries.loc["COG2021", "opt_expiry"] == pd.Timestamp("2020-12-23")  # bbg date beats the ICE rule
    assert set(m.options.contract) <= set(m.expiries.index)
    assert m.options.groupby(["date", "contract", "cp", "strike"]).size().max() == 1


@pytest.mark.real
def test_quality_report(real):
    q = quality_report(real)
    assert len(q) == 71 and q.loc["COK2022", "n_strikes"] > 100
    assert (q.missing_settle_share < 0.5).all()
