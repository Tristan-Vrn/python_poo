"""Un signal donne un score par actif. Les scores élevés sont prioritaires."""

from abc import ABC, abstractmethod
from statistics import stdev

from .exceptions import ConfigurationError, StrategyError


def daily_volatility(returns):
    """Même convention pour le classement, la pondération et le Sharpe."""
    risk = stdev(returns)
    # Des rendements constants peuvent différer de quelques arrondis flottants.
    return 0.0 if risk <= 1e-12 else risk


class Signal(ABC):
    lookback = 1  # Nombre de clôtures nécessaires, toutes antérieures à l'ordre.
    needs_caps = False

    @abstractmethod
    def score(self, closes, cap):
        """Reçoit les clôtures dans l'ordre chronologique et la capitalisation."""


class AllAssets(Signal):
    def score(self, closes, cap):
        return 0


class MarketCap(Signal):
    needs_caps = True

    def score(self, closes, cap):
        return cap


class Momentum(Signal):
    def __init__(self, period):
        if type(period) is not int or period < 1:
            raise ConfigurationError("Le momentum exige au moins un jour.")
        self.lookback = period + 1

    def score(self, closes, cap):
        return closes[-1] / closes[-self.lookback] - 1


class Volatility(Signal):
    def __init__(self, period):
        if type(period) is not int or period < 2:
            raise ConfigurationError("La volatilité exige au moins deux rendements.")
        self.lookback = period + 1

    def compute(self, closes):
        window = closes[-self.lookback:]
        return daily_volatility(b / a - 1 for a, b in zip(window, window[1:]))

    def score(self, closes, cap):
        # Un risque plus faible donne un score plus élevé.
        return -self.compute(closes)


class SmartMomentum(Signal):
    """Rendement sur la période divisé par la volatilité quotidienne observée."""

    def __init__(self, period):
        self.momentum = Momentum(period)
        self.volatility = Volatility(period)
        self.lookback = period + 1

    def score(self, closes, cap):
        risk = self.volatility.compute(closes)
        if risk == 0:
            raise StrategyError("Smart Momentum indéfini : volatilité nulle.")
        return self.momentum.score(closes, cap) / risk
