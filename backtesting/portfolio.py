"""Portefeuille entièrement investi, avec frais proportionnels facultatifs."""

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
    def __init__(self, initial_value=100, fee_rate=0):
        if not isfinite(initial_value) or initial_value <= 0:
            raise ConfigurationError("La valeur initiale doit être strictement positive.")
        self._initial_value = initial_value
        if type(fee_rate) not in (int, float) or not 0 <= fee_rate < 1:
            raise ConfigurationError("fee_rate doit être une fraction dans [0, 1[.")
        self.fee_rate = fee_rate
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

    def _fees(self, weights, prices, value):
        if not self.fee_rate:
            return 0.0
        if not self._quantities:
            # Capital initial = achat + commission sur cet achat.
            return value * self.fee_rate / (1 + self.fee_rate)

        old = self._values(prices)
        # Une sortie complète est une vente, même si l'actif disparaît des cibles.
        assets = sorted(old.keys() | weights.keys())
        # Le montant investi dépend des frais, qui dépendent eux-mêmes des ordres.
        # Chercher par dichotomie le capital net qui épuise exactement le budget.
        low, high = 0.0, value
        for _ in range(55):  # Suffisant pour les 53 bits de précision d'un float.
            net = (low + high) / 2
            volume = sum(abs(net * weights.get(a, 0) - old.get(a, 0)) for a in assets)
            if net + self.fee_rate * volume > value:
                high = net
            else:
                low = net
        return value - low

    def rebalance(self, weights, prices):
        validate_weights(weights)
        value = self.get_value(prices)
        fees = self._fees(weights, prices, value)
        self._quantities = {
            asset: (value - fees) * weight / _price(prices, asset)
            for asset, weight in weights.items() if weight > 0
        }
        return fees
