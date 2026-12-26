"""Portefeuille entièrement investi, sans frais, avec quantités fractionnaires."""

from math import isclose, isfinite

from .exceptions import ConfigurationError, DataError, StrategyError


def validate_weights(weights):
    if (any(not isfinite(w) or w < 0 for w in weights.values())
            or not isclose(sum(weights.values()), 1, abs_tol=1e-10)):
        raise StrategyError("Les poids doivent être positifs ou nuls et totaliser 1.")


def _price(prices, asset):
    value = prices.get(asset)
    if value is None or not isfinite(value) or value <= 0:
        raise DataError(f"Clôture absente ou invalide pour {asset}.")
    return value


class Portfolio:
    def __init__(self, initial_value=100):
        if not isfinite(initial_value) or initial_value <= 0:
            raise ConfigurationError("La valeur initiale doit être strictement positive.")
        self._initial_value = initial_value
        self._quantities = {}

    def _values(self, prices):
        return {asset: qty * _price(prices, asset)
                for asset, qty in self._quantities.items()}

    def get_value(self, prices):
        if not self._quantities:
            return self._initial_value
        return sum(self._values(prices).values())

    def get_weights(self, prices):
        values = self._values(prices)
        total = sum(values.values())
        return {asset: value / total for asset, value in values.items()}

    def rebalance(self, weights, prices):
        validate_weights(weights)
        value = self.get_value(prices)
        self._quantities = {
            asset: value * weight / _price(prices, asset)
            for asset, weight in weights.items() if weight > 0
        }
