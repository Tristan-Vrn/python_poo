"""Exemple reproductible hors ligne sur des cours fictifs."""

from backtesting import run_backtest

CONFIG = {
    "start_date": "2026-01-01",
    "end_date": "2026-01-03",
    "initial_value": 100,
    "source": "csv",
    "data_dir": "data/example",
    "universe": {"type": "market", "assets": ["bitcoin", "ethereum"]},
    "strategy": {"signal": "all", "weighting": "equal"},
    "rebalance": "daily",
    "risk_free_rate": 0.0,
}


if __name__ == "__main__":
    result = run_backtest(CONFIG)
    print(result)
    result.export_csv("outputs")
