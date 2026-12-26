"""Le moteur ne connaît ni les API externes ni les formules de sélection."""

from collections import deque
from datetime import UTC, date, datetime, timedelta
from math import isfinite
from pathlib import Path

from .data import APISource, CSVSource
from .exceptions import ConfigurationError, DataError
from .portfolio import Portfolio
from .results import BacktestResult, compute_metrics
from .strategy import build_strategy

DAY = timedelta(days=1)


def is_rebalance(day, start, frequency):
    if day == start or frequency == "daily":
        return True
    if frequency == "weekly":
        return (day - start).days % 7 == 0
    return frequency == "monthly" and day.day == 1


class BacktestEngine:
    def __init__(self, source, strategy):
        self.source = source
        self.strategy = strategy

    def run(self, start, end, universe, frequency, initial_value, risk_free_rate):
        portfolio = Portfolio(initial_value)
        try:
            first = start - self.strategy.lookback * DAY
        except OverflowError as exc:
            raise ConfigurationError("Fenêtre historique trop longue.") from exc
        assets = self.source.get_universe(universe.get("category"), universe.get("assets"))
        prices = self.source.get_prices(assets, first, end)
        missing = set(assets)
        for closes in prices.values():
            missing.difference_update(closes)
        if missing:
            raise DataError(f"Aucune clôture pour {sorted(missing)}.")
        caps = {}
        if self.strategy.needs_caps:
            caps = self.source.get_market_caps(assets, start - DAY, end - DAY)

        # Les fenêtres glissantes sont alimentées APRÈS la décision de chaque jour.
        histories = {a: deque(maxlen=self.strategy.lookback) for a in assets}
        track, targets, effective = {}, {}, {}
        for offset in range((end - first).days + 1):
            day = first + offset * DAY
            closes = prices.get(day, {})
            for asset, history in histories.items():
                if history and asset not in closes:
                    raise DataError(f"Clôture manquante pour {asset} le {day}.")
            if day >= start:
                value = portfolio.get_value(closes)
                if is_rebalance(day, start, frequency):
                    past = {asset: list(window) for asset, window in histories.items()}
                    weights = self.strategy.compute_weights(past, caps.get(day - DAY, {}))
                    portfolio.rebalance(weights, closes)
                    targets[day] = weights
                track[day] = value / initial_value * 100
                effective[day] = portfolio.get_weights(closes)
            for asset, close in closes.items():
                histories[asset].append(close)

        metrics = compute_metrics(list(track.values()), risk_free_rate)
        return BacktestResult(track, targets, effective, metrics, initial_value, self.source.directory)


def validate_universe(universe):
    if not isinstance(universe, dict):
        raise ConfigurationError("universe doit être un dictionnaire.")
    category, assets = universe.get("category"), universe.get("assets")
    if universe.get("type") == "thematic":
        if set(universe) != {"type", "category"} or not isinstance(category, str) or not category:
            raise ConfigurationError("Un univers thématique exige un identifiant category.")
    elif universe.get("type") == "market" and set(universe) <= {"type", "assets"}:
        if "assets" in universe and (not isinstance(assets, list) or not assets
                                     or not all(isinstance(a, str) and a for a in assets)):
            raise ConfigurationError("assets doit contenir des identifiants CoinGecko.")
    else:
        raise ConfigurationError("Univers attendu : market ou thematic.")


def run_backtest(config):
    """Construit les composants à partir du dictionnaire et exécute la simulation."""
    allowed = {"start_date", "end_date", "initial_value", "source", "data_dir",
               "universe", "strategy", "rebalance", "risk_free_rate"}
    if not isinstance(config, dict) or config.keys() - allowed:
        raise ConfigurationError("Configuration invalide ou option inconnue.")
    try:
        start = date.fromisoformat(config["start_date"])
        end = date.fromisoformat(config["end_date"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigurationError("start_date et end_date attendues au format AAAA-MM-JJ.") from exc
    if end < start:
        raise ConfigurationError("La fin précède le début.")
    initial = config.get("initial_value", 100)
    rate = config.get("risk_free_rate", 0)
    if any(type(n) not in (int, float) or not isfinite(n) for n in (initial, rate)) or rate <= -1:
        raise ConfigurationError("Capital ou taux sans risque invalide.")
    frequency = config.get("rebalance", "monthly")
    if frequency not in ("once", "daily", "weekly", "monthly"):
        raise ConfigurationError("Fréquence de rééquilibrage inconnue.")

    universe = config.get("universe", {"type": "market"})
    validate_universe(universe)
    strategy = build_strategy(config.get("strategy", {}))
    if "data_dir" in config and not isinstance(config["data_dir"], (str, Path)):
        raise ConfigurationError("data_dir doit être un chemin.")
    if config.get("source", "csv") == "csv":
        source = CSVSource(config.get("data_dir", "data/example"))
    elif config["source"] == "api":
        folder = Path("data/downloads") / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        source = APISource(config.get("data_dir", folder))
    else:
        raise ConfigurationError("Source attendue : csv ou api.")
    return BacktestEngine(source, strategy).run(start, end, universe, frequency, initial, rate)
