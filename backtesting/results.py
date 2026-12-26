"""Historique quotidien et indicateurs sur un calendrier crypto de 365 jours."""

import csv
from dataclasses import dataclass
from datetime import date
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

from .exceptions import DataError


def compute_metrics(values, risk_free_rate=0):
    returns = [b / a - 1 for a, b in zip(values, values[1:])]
    total = values[-1] / values[0] - 1
    daily_vol = stdev(returns) if len(returns) >= 2 else None
    daily_rf = (1 + risk_free_rate) ** (1 / 365) - 1
    peak = values[0]
    drawdown = 0
    for value in values:
        peak = max(peak, value)
        drawdown = min(drawdown, value / peak - 1)
    return {
        "total_return": total,
        "annualized_return": (1 + total) ** (365 / len(returns)) - 1 if returns else None,
        "annualized_volatility": daily_vol * sqrt(365) if daily_vol is not None else None,
        "sharpe": (mean(returns) - daily_rf) / daily_vol * sqrt(365) if daily_vol else None,
        "max_drawdown": drawdown,
    }


@dataclass
class BacktestResult:
    track_record: dict[date, float]
    target_weights: dict[date, dict[str, float]]
    effective_weights: dict[date, dict[str, float]]
    metrics: dict[str, float | None]
    initial_value: float
    data_dir: Path

    def __str__(self):
        first, last = next(iter(self.track_record)), next(reversed(self.track_record))
        lines = [f"Backtest du {first} au {last}",
                 f"Indice final (base 100) : {self.track_record[last]:.2f}"]
        labels = {
            "total_return": "Rendement total",
            "annualized_return": "Rendement annualisé",
            "annualized_volatility": "Volatilité annualisée",
            "sharpe": "Ratio de Sharpe",
            "max_drawdown": "Perte maximale depuis un sommet",
        }
        for key, value in self.metrics.items():
            fmt = ".3f" if key == "sharpe" else ".2%"
            lines.append(f"{labels[key]} : {format(value, fmt) if value is not None else 'n.d.'}")
        return "\n".join(lines)

    def export_csv(self, directory):
        folder = Path(directory)

        def write(name, columns, rows):
            with (folder / f"{name}.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream)
                writer.writerow(columns)
                writer.writerows(rows)

        try:
            folder.mkdir(parents=True, exist_ok=True)
            write("track_record", ("date", "index", "value"),
                  ((d, index, index * self.initial_value / 100)
                   for d, index in self.track_record.items()))
            for name, history in (("target_weights", self.target_weights),
                                  ("effective_weights", self.effective_weights)):
                write(name, ("date", "coin_id", "weight"),
                      ((day, asset, weight) for day, weights in history.items()
                       for asset, weight in sorted(weights.items())))
            write("metrics", ("metric", "value"), self.metrics.items())
        except OSError as exc:
            raise DataError(f"Export impossible dans {folder}.") from exc
