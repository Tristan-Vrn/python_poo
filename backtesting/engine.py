"""Le moteur ne connaît ni les API externes ni les formules de sélection."""

from collections import deque
from datetime import UTC, date, datetime, timedelta
from math import isfinite
from pathlib import Path

from .data import CSVSource, api_collection, check_api_dates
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

    def run(self, start, end, universe, frequency, initial_value, risk_free_rate, fee_rate=0):
        portfolio = Portfolio(initial_value, fee_rate)
        if fee_rate and start == end:
            raise ConfigurationError("Les frais d'entrée exigent au moins deux clôtures.")
        try:
            first = start - self.strategy.lookback * DAY
        except OverflowError as exc:
            raise ConfigurationError("Fenêtre historique trop longue.") from exc
        assets = self.source.get_universe(universe.get("category"), universe.get("assets"))
        snapshot = self.source.snapshot_date
        if universe.get("require_prior_snapshot") and (snapshot is None or snapshot >= start):
            raise DataError("Une photographie datée avant le début du backtest est requise.")
        prices = self.source.get_prices(assets, first, end)
        # Seule une première cotation vérifiée peut justifier une série entièrement vide.
        assets = {a: pair for a, pair in assets.items()
                  if self.source.listed_on.get(a, end) <= end}
        missing = set(assets)
        for closes in prices.values():
            missing.difference_update(closes)
        if missing:
            raise DataError(f"Aucune clôture pour {sorted(missing)}.")
        if universe.get("strict_history") and self.source.unverified_listings:
            raise DataError(f"Début de cotation non vérifié : {self.source.unverified_listings}.")
        caps = {}
        if self.strategy.needs_caps:
            caps = self.source.get_market_caps(assets, start - DAY, end - DAY)

        # Les fenêtres glissantes sont alimentées APRÈS la décision de chaque jour.
        histories = {a: deque(maxlen=self.strategy.lookback) for a in assets}
        track, targets, effective, fees = {}, {}, {}, {}
        for offset in range((end - first).days + 1):
            day = first + offset * DAY
            closes = prices.get(day, {})
            for asset, history in histories.items():
                if history and asset not in closes:
                    raise DataError(f"Clôture manquante pour {asset} le {day}.")
            if day >= start:
                # La variation entre J−1 et J revient aux positions détenues AVANT l'ordre.
                value = portfolio.get_value(closes)
                if is_rebalance(day, start, frequency):
                    past = {asset: list(window) for asset, window in histories.items()}
                    weights = self.strategy.compute_weights(past, caps.get(day - DAY, {}))
                    cost = portfolio.rebalance(weights, closes)
                    if fee_rate:
                        fees[day] = cost
                    # Indice initial avant achat : le premier rendement inclut l'entrée.
                    if day != start:
                        value -= cost
                    targets[day] = weights
                track[day] = value / initial_value * 100
                effective[day] = portfolio.get_weights(closes)
            for asset, close in closes.items():
                histories[asset].append(close)

        metrics = compute_metrics(list(track.values()), risk_free_rate)
        return BacktestResult(track, targets, effective, metrics, initial_value,
                              self.source.directory, snapshot, self.source.unverified_listings,
                              fees=fees)


def validate_universe(universe):
    if not isinstance(universe, dict):
        raise ConfigurationError("universe doit être un dictionnaire.")
    flags = {"strict_history", "require_prior_snapshot"}
    for key in flags:
        if key in universe and type(universe[key]) is not bool:
            raise ConfigurationError(f"{key} doit être un booléen.")
    keys = universe.keys() - flags
    category, assets = universe.get("category"), universe.get("assets")
    if universe.get("type") == "thematic":
        if keys != {"type", "category"} or not isinstance(category, str) or not category:
            raise ConfigurationError("Un univers thématique exige un identifiant category.")
    elif universe.get("type") == "market" and keys <= {"type", "assets", "tag_category"}:
        if "tag_category" in keys:
            tag = universe["tag_category"]
            if not isinstance(tag, str) or not tag:
                raise ConfigurationError("tag_category doit être un identifiant de thème.")
        if "assets" in universe and (not isinstance(assets, list) or not assets
                                     or not all(isinstance(a, str) and a for a in assets)):
            raise ConfigurationError("assets doit contenir des identifiants CoinGecko.")
    else:
        raise ConfigurationError("Univers attendu : market ou thematic.")


def run_backtest(config):
    """Construit les composants à partir du dictionnaire et exécute la simulation."""
    allowed = {"start_date", "end_date", "initial_value", "source", "data_dir",
               "universe", "strategy", "rebalance", "risk_free_rate", "fee_rate"}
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
    arguments = (start, end, universe, frequency, initial, rate, config.get("fee_rate", 0))
    if config.get("source", "csv") == "csv":
        source = CSVSource(config.get("data_dir", "data/example"))
        return BacktestEngine(source, strategy).run(*arguments)
    if config["source"] != "api":
        raise ConfigurationError("Source attendue : csv ou api.")
    # La première capitalisation nécessaire précède l'achat d'un jour.
    # Les CSV archivés ne sont pas soumis à la fenêtre mobile de l'API.
    if start == date.min:
        raise ConfigurationError("Fenêtre historique trop longue.")
    check_api_dates(end, start - DAY if strategy.needs_caps else None)
    default = Path("data/downloads") / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    folder = Path(config.get("data_dir", default))
    with api_collection(folder, universe.get("tag_category")) as source:
        result = BacktestEngine(source, strategy).run(*arguments)
    result.data_dir = folder
    return result
