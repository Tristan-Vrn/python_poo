"""Exemple fictif par défaut ; étude comparative hors ligne avec --study."""

import argparse
import csv
from pathlib import Path

from backtesting import run_backtest
from backtesting.data import CSVSource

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


STUDY_DATA = Path(__file__).resolve().parent / "data" / "study_2026"
MARKET = {"type": "market", "strict_history": True}
TOP_TEN = {"signal": "market_cap", "top_n": 10}
SCENARIOS: dict[str, dict] = {
    "bitcoin": {
        "universe": MARKET | {"assets": ["bitcoin"]},
        "rebalance": "once",
        "strategy": {"signal": "all", "weighting": "equal"},
    },
    "top10_cap": {
        "strategy": TOP_TEN | {"weighting": "market_cap", "max_weight": 0.20},
    },
    "top10_equal": {
        "strategy": TOP_TEN | {"weighting": "equal"},
    },
    "momentum": {
        "strategy": {"signal": "momentum", "period": 30, "top_n": 5, "weighting": "equal"},
    },
    "low_vol": {
        "strategy": {"signal": "volatility", "period": 30, "top_n": 5,
                     "weighting": "inverse_volatility"},
    },
    "defi": {
        "universe": {"type": "thematic", "category": "decentralized-finance-defi",
                     "strict_history": True},
        "strategy": {"signal": "market_cap", "weighting": "market_cap", "max_weight": 0.30},
    },
}


def run_study():
    """Les six scénarios de référence restent bruts, indépendamment du laboratoire."""
    common = {
        "source": "csv", "data_dir": STUDY_DATA, "universe": MARKET,
        "start_date": "2026-03-01", "end_date": "2026-11-30",
        "initial_value": 100, "risk_free_rate": 0.0, "rebalance": "monthly",
    }
    results = {}
    for name, scenario in SCENARIOS.items():
        config = common | scenario
        # Même condition d'entrée, y compris pour les indices sans signal sur 30 jours.
        config["strategy"] = scenario["strategy"] | {"min_history": 31}
        results[name] = run_backtest(config)
    return results


def export_study(results, folder):
    from visualisation import create_report

    for name, result in results.items():
        result.export_csv(folder / name)
    with (folder / "comparaison.csv").open("w", newline="", encoding="utf-8") as stream:
        columns = ["strategy", "final_index", *results["bitcoin"].metrics]
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for name, result in results.items():
            final = next(reversed(result.track_record.values()))
            writer.writerow({"strategy": name, "final_index": final, **result.metrics})

    pairs = CSVSource(STUDY_DATA).get_universe()
    tickers = {coin: pair.removesuffix("USDT") for coin, pair in pairs.items()}
    create_report(results, tickers, folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", action="store_true", help="Comparer les six stratégies de 2026")
    if parser.parse_args().study:
        output = Path("outputs/study_2026")
        export_study(run_study(), output)
        print(f"Comparaison et graphiques : {output.resolve()}")
    else:
        result = run_backtest(CONFIG)
        print(result)
        result.export_csv("outputs")
