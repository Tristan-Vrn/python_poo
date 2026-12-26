"""Pondérations brutes, normalisation et contraintes."""

from abc import ABC, abstractmethod
from math import isfinite

from .exceptions import ConfigurationError, StrategyError
from .signals import Volatility


class Weighting(ABC):
    lookback = 1
    needs_caps = False

    @abstractmethod
    def raw(self, closes, cap):
        """Contribution positive d'un actif avant normalisation."""

    def compute(self, selected, histories, caps):
        raw = {a: self.raw(histories[a], caps.get(a)) for a in selected}
        total = sum(raw.values())
        if total <= 0 or not isfinite(total):
            raise StrategyError("Pondération impossible à normaliser.")
        return {a: v / total for a, v in raw.items()}


class EqualWeight(Weighting):
    def raw(self, closes, cap):
        return 1


class MarketCapWeight(Weighting):
    needs_caps = True

    def raw(self, closes, cap):
        return cap


class InverseVolatility(Weighting):
    def __init__(self, period):
        self.volatility = Volatility(period)
        self.lookback = self.volatility.lookback

    def raw(self, closes, cap):
        risk = self.volatility.compute(closes)
        if risk == 0:
            raise StrategyError("Impossible d'inverser une volatilité nulle.")
        return 1 / risk


class Constraint(ABC):
    @abstractmethod
    def apply(self, weights):
        """Retourne des poids respectant la contrainte."""


class MaxWeight(Constraint):
    def __init__(self, limit):
        if type(limit) not in (int, float) or not 0 < limit <= 1:
            raise ConfigurationError("max_weight doit être dans ]0, 1].")
        self.limit = limit

    def apply(self, weights):
        if len(weights) * self.limit < 1 - 1e-12:
            raise StrategyError("Trop peu d'actifs pour respecter le plafond.")
        # Figer les poids qui dépassent, puis répartir le solde au prorata.
        free = dict(weights)
        fixed = {}
        while free:
            remaining = 1 - sum(fixed.values())
            total = sum(free.values())
            if total <= 0:
                raise StrategyError("Redistribution impossible.")
            scaled = {a: remaining * w / total for a, w in free.items()}
            excess = [a for a, w in scaled.items() if w > self.limit]
            if not excess:
                return {**fixed, **scaled}
            for asset in excess:
                fixed[asset] = self.limit
                del free[asset]
        return fixed
