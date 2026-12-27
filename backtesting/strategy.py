"""Assemblage des composants indépendamment du calendrier du moteur."""

from dataclasses import dataclass

from .exceptions import ConfigurationError, DataError, StrategyError
from .portfolio import validate_weights
from .signals import AllAssets, MarketCap, Momentum, Signal, SmartMomentum, Volatility
from .weighting import (Constraint, EqualWeight, InverseVolatility,
                        MarketCapWeight, MaxWeight, Weighting)


@dataclass
class TopN:
    n: int | None = None

    def __post_init__(self):
        if self.n is not None and (type(self.n) is not int or self.n < 1):
            raise ConfigurationError("top_n doit être un entier positif.")

    def select(self, scores):
        return sorted(scores, key=lambda a: (-scores[a], a))[:self.n]


@dataclass
class Strategy:
    signal: Signal
    selection: TopN
    weighting: Weighting
    constraints: tuple[Constraint, ...] = ()
    min_history: int = 1

    @property
    def lookback(self):
        # Le seuil d'entrée peut dépasser la fenêtre utilisée pour calculer le score.
        return max(self.min_history, self.signal.lookback, self.weighting.lookback)

    @property
    def needs_caps(self):
        return self.signal.needs_caps or self.weighting.needs_caps

    def compute_weights(self, histories, caps):
        """Filtrer avant de classer, puis appliquer les contraintes aux poids normalisés."""
        eligible = {a: values for a, values in histories.items()
                    if len(values) >= self.lookback}
        if not eligible:
            raise StrategyError("Aucun actif ne dispose d'un historique suffisant.")
        if self.needs_caps:
            missing = eligible.keys() - caps.keys()
            if missing:
                raise DataError(f"Capitalisation historique absente pour {sorted(missing)}.")
        scores = {a: self.signal.score(values, caps.get(a))
                  for a, values in eligible.items()}
        selected = self.selection.select(scores)
        weights = self.weighting.compute(selected, eligible, caps)
        for constraint in self.constraints:
            weights = constraint.apply(weights)
        validate_weights(weights)
        return weights


SIGNALS = {
    "all": lambda period: AllAssets(),
    "market_cap": lambda period: MarketCap(),
    "momentum": Momentum,
    "smart_momentum": SmartMomentum,
    "volatility": Volatility,
}
WEIGHTINGS = {
    "equal": lambda period: EqualWeight(),
    "market_cap": lambda period: MarketCapWeight(),
    "inverse_volatility": InverseVolatility,
}
CONSTRAINTS = {"max_weight": MaxWeight}


def build_strategy(config):
    if not isinstance(config, dict):
        raise ConfigurationError("strategy doit être un dictionnaire.")
    unknown = config.keys() - ({"signal", "period", "min_history", "top_n", "weighting"}
                               | CONSTRAINTS.keys())
    if unknown:
        raise ConfigurationError(f"Options de stratégie inconnues : {unknown}")
    period = config.get("period", 30)
    minimum = config.get("min_history", 1)
    if type(minimum) is not int or minimum < 1:
        raise ConfigurationError("min_history doit être un nombre positif de clôtures.")
    if config.get("signal", "all") == "all" and config.get("top_n") is not None:
        raise ConfigurationError("top_n exige un signal de classement, par exemple market_cap.")
    try:
        signal = SIGNALS[config.get("signal", "all")]
        weighting = WEIGHTINGS[config.get("weighting", "equal")]
    except (KeyError, TypeError) as exc:
        raise ConfigurationError("Signal ou pondération inconnu.") from exc
    constraints = tuple(cls(config[key]) for key, cls in CONSTRAINTS.items() if key in config)
    return Strategy(signal(period), TopN(config.get("top_n")), weighting(period), constraints, minimum)
