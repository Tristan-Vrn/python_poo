from math import sqrt

import pytest

from backtesting.exceptions import ConfigurationError, DataError, StrategyError
from backtesting.portfolio import Portfolio
from backtesting.signals import Momentum, SmartMomentum, Volatility
from backtesting.strategy import TopN, build_strategy
from backtesting.weighting import MaxWeight


def test_portfolio_drift_and_sale():
    portfolio = Portfolio(200)
    portfolio.rebalance({"a": 0.5, "b": 0.5}, {"a": 10, "b": 20})
    prices = {"a": 11, "b": 20}
    assert portfolio.get_value(prices) == pytest.approx(210)
    assert portfolio.get_weights(prices) == pytest.approx({"a": 110/210, "b": 100/210})
    portfolio.rebalance({"b": 1}, prices)
    assert portfolio.get_value({"b": 22}) == pytest.approx(231)
    with pytest.raises(DataError):
        portfolio.get_value({})
    with pytest.raises(StrategyError):
        portfolio.rebalance({"a": 1.1, "b": -0.1}, prices)


def test_ranking_and_ties():
    assert Momentum(2).score([10, 100, 110, 120], None) == pytest.approx(0.2)
    assert Volatility(2).score([100, 110, 99], None) == pytest.approx(-0.2 / sqrt(2))
    assert TopN(2).select({"b": 3, "a": 3, "c": 1}) == ["a", "b"]


def test_smart_momentum_uses_signed_return_and_sample_volatility():
    signal = SmartMomentum(2)
    assert signal.lookback == 3
    # +10 % puis -10 % : rendement composé de -1 %, pas une moyenne nulle.
    assert signal.score([1, 100, 110, 99], None) == pytest.approx(-0.01 / sqrt(0.02))
    with pytest.raises(StrategyError, match="nulle"):
        signal.score([100, 100, 100], None)
    with pytest.raises(ConfigurationError):
        SmartMomentum(1)
    histories = {"fort": [100, 130, 117], "stable": [100, 104, 110]}
    for name, winner in [("momentum", "fort"), ("smart_momentum", "stable")]:
        strategy = build_strategy({"signal": name, "period": 2, "top_n": 1})
        assert strategy.compute_weights(histories, {}) == {winner: 1}


def test_fees_on_entry_no_trade_and_total_replacement():
    portfolio = Portfolio(101, fee_rate=0.01)
    prices = {"a": 5, "b": 10}
    assert portfolio.rebalance({"a": 1}, prices) == pytest.approx(1)
    assert portfolio.get_value(prices) == pytest.approx(100)
    assert portfolio.rebalance({"a": 1}, prices) == 0
    # Vente pour 100, puis achat pour 99 / 1,01 : pas de financement extérieur.
    fee = portfolio.rebalance({"b": 1}, prices)
    assert fee == pytest.approx(1 + 0.01 * 99 / 1.01)
    assert portfolio.get_value(prices) == pytest.approx(99 / 1.01)
    assert portfolio.get_weights(prices) == {"b": 1}


def test_partial_trade_only_charges_the_difference():
    portfolio = Portfolio(101, fee_rate=0.01)
    prices = {"a": 1, "b": 1}
    portfolio.rebalance({"a": 0.5, "b": 0.5}, prices)
    prices["a"] = 1.2
    # Avant : 60 et 50. Après : 54,95 chacun. Vente 5,05 et achat 4,95.
    fee = portfolio.rebalance({"a": 0.5, "b": 0.5}, prices)
    assert fee == pytest.approx(0.1)
    assert portfolio.get_value(prices) == pytest.approx(109.9)


def test_inverse_volatility_and_filtering():
    strategy = build_strategy({"signal": "volatility", "period": 2, "top_n": 2,
                               "weighting": "inverse_volatility"})
    histories = {"a": [100, 110, 99], "b": [100, 120, 96],
                 "c": [100, 150, 75], "new": [100]}
    assert strategy.compute_weights(histories, {}) == pytest.approx({"a": 2/3, "b": 1/3})
    with pytest.raises(StrategyError, match="nulle"):
        strategy.compute_weights({"a": [10, 10, 10]}, {})


def test_rounding_noise_is_not_investable_risk():
    strategy = build_strategy({"period": 4, "weighting": "inverse_volatility"})
    with pytest.raises(StrategyError, match="nulle"):
        strategy.compute_weights({"a": [100 * 1.01 ** day for day in range(5)]}, {})


def test_common_history_does_not_change_signal_period():
    strategy = build_strategy({"signal": "momentum", "period": 1, "min_history": 3, "top_n": 1})
    histories = {"a": [1, 10, 9], "b": [10, 10, 11], "new": [1, 10]}
    assert strategy.compute_weights(histories, {}) == {"b": 1}
    with pytest.raises(ConfigurationError, match="min_history"):
        build_strategy({"min_history": 0})
    with pytest.raises(ConfigurationError, match="classement"):
        build_strategy({"top_n": 10})


def test_redistribution_may_need_several_passes():
    weights = MaxWeight(0.4).apply({"a": 0.8, "b": 0.18, "c": 0.02})
    assert weights == pytest.approx({"a": 0.4, "b": 0.4, "c": 0.2})
    with pytest.raises(StrategyError):
        MaxWeight(0.4).apply({"a": 0.7, "b": 0.3})


@pytest.mark.parametrize("options", [
    {"period": 1, "signal": "volatility"}, {"signal": "unknown"}, {"weighting": "unknown"},
    {"top_n": 0}, {"max_weight": -1}, {"period": 0, "signal": "momentum"}, {"top": 4},
])
def test_bad_options(options):
    with pytest.raises(ConfigurationError):
        build_strategy(options)
