from src.config import load_config


def test_config_values():
    cfg = load_config()
    assert cfg["sizing"]["vega_target"] == 10_000
    assert cfg["costs"]["half_spread_vol"] == 0.75
    assert cfg["contract"]["size_bbl"] == 1000
    assert cfg["legs"]["P10"] == {"cp": "P", "delta": -0.10}
    assert cfg["legs"]["ATM"] == {"cp": "C", "delta": 0.50}
    assert cfg["smile"]["min_option_price"] == 0.02
    assert {v["id"] for v in cfg["variants"]} >= {"base", "weekly", "unhedged"}
    assert cfg["regimes"]["crisis_2022"] == ["2022-02-01", "2022-07-31"]
