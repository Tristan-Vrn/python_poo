"""Historique quotidien et indicateurs sur un calendrier crypto de 365 jours."""

import csv
from dataclasses import dataclass, field
from datetime import date
from math import sqrt
from pathlib import Path
from statistics import mean

from .exceptions import DataError
from .signals import daily_volatility


def drawdowns(values):
    """Recul signé par rapport au plus haut atteint jusqu'à chaque clôture."""
    peak = values[0]
    series = []
    for value in values:
        peak = max(peak, value)
        series.append(value / peak - 1)
    return series


def compute_metrics(values, risk_free_rate=0):
    """Les n clôtures fournissent n−1 rendements simples, sur une année crypto de 365 jours."""
    returns = [b / a - 1 for a, b in zip(values, values[1:])]
    growth = values[-1] / values[0]
    annualized = None
    if returns:
        try:
            annualized = growth ** (365 / len(returns)) - 1
        except OverflowError:
            # Une extrapolation hors plage ne doit pas invalider les autres mesures.
            annualized = None
    daily_vol = daily_volatility(returns) if len(returns) >= 2 else None
    # Le Sharpe compare deux taux journaliers, pas la performance composée annualisée.
    daily_rf = (1 + risk_free_rate) ** (1 / 365) - 1
    return {
        "total_return": growth - 1,
        "annualized_return": annualized,
        "annualized_volatility": daily_vol * sqrt(365) if daily_vol is not None else None,
        "sharpe": (mean(returns) - daily_rf) / daily_vol * sqrt(365) if daily_vol else None,
        "max_drawdown": min(drawdowns(values)),
    }


@dataclass
class BacktestResult:
    track_record: dict[date, float]
    target_weights: dict[date, dict[str, float]]
    effective_weights: dict[date, dict[str, float]]
    metrics: dict[str, float | None]
    initial_value: float
    data_dir: Path | None = None
    snapshot_date: date | None = None
    unverified_listings: tuple[str, ...] = ()
    fees: dict[date, float] = field(default_factory=dict)

    def __str__(self):
        first, last = next(iter(self.track_record)), next(reversed(self.track_record))
        lines = [f"Backtest du {first} au {last}",
                 f"Indice final (base 100) : {self.track_record[last]:.2f}"]
        lines.append(f"Univers fixe : {self.snapshot_date or 'date non renseignée'}")
        if self.fees:
            lines.append(f"Frais payés : {sum(self.fees.values()):.4f} USDT")
        if self.snapshot_date is None or self.snapshot_date >= first:
            lines.append("Composition historique non garantie : biais de survivance possible.")
        if self.unverified_listings:
            lines.append("Début de cotation non vérifié : " + ", ".join(self.unverified_listings))
        if first != last and self.metrics["annualized_return"] is None:
            lines.append("Annualisation hors plage numérique.")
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
                writer = csv.writer(stream, lineterminator="\n")
                writer.writerow(columns)
                writer.writerows(rows)

        try:
            folder.mkdir(parents=True, exist_ok=True)
            columns = ["date", "index", "value"]
            if self.fees:
                columns.append("fee_usdt")
            rows = []
            for day, index in self.track_record.items():
                row = [day, index, index * self.initial_value / 100]
                if self.fees:
                    row.append(self.fees.get(day, 0))
                rows.append(row)
            write("track_record", columns, rows)
            for name, history in (("target_weights", self.target_weights),
                                  ("effective_weights", self.effective_weights)):
                write(name, ("date", "coin_id", "weight"),
                      ((day, asset, weight) for day, weights in history.items()
                       for asset, weight in sorted(weights.items())))
            write("metrics", ("metric", "value"), self.metrics.items())
        except OSError as exc:
            raise DataError(f"Export impossible dans {folder}.") from exc
