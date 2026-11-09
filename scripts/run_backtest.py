"""Run all config variants on the real data. Usage: python scripts/run_backtest.py"""
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.backtest import run_backtest
from src.config import load_config
from src.data_loader import load_market, quality_report

cfg = load_config()
(ROOT / cfg["paths"]["outputs_dir"] / "tables").mkdir(parents=True, exist_ok=True)
(ROOT / cfg["paths"]["processed_dir"]).mkdir(parents=True, exist_ok=True)
logging.basicConfig(filename=ROOT / cfg["paths"]["outputs_dir"] / "run_log.txt", filemode="w",
                    level=logging.INFO, format="%(levelname)s %(message)s")
m = load_market(cfg)
quality_report(m).to_csv(ROOT / cfg["paths"]["outputs_dir"] / "tables" / "data_quality.csv")
daily, summary = run_backtest(m, cfg)
daily.to_csv(ROOT / cfg["paths"]["processed_dir"] / "trades_daily.csv", index=False)
summary.to_csv(ROOT / cfg["paths"]["processed_dir"] / "trades_summary.csv", index=False)
print(len(summary), "summary rows;", len(daily), "daily rows")
