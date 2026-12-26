import csv
from datetime import date
from math import sqrt

import pytest

from backtesting import run_backtest
from backtesting.engine import is_rebalance
from backtesting.exceptions import ConfigurationError, DataError, StrategyError
from backtesting.results import compute_metrics
from main import CONFIG

FIRST = date(2026, 1, 1)
SECOND = date(2026, 1, 2)
LAST = date(2026, 1, 3)


def test_hold_vs_daily():
    hold = run_backtest(dict(CONFIG, rebalance="once"))
    daily = run_backtest(CONFIG)
    assert list(hold.track_record.values()) == pytest.approx([100, 105, 110])
    assert list(daily.track_record.values()) == pytest.approx([100, 105, 110.25])
    assert list(hold.target_weights) == [FIRST]
    assert hold.effective_weights[SECOND]["bitcoin"] == pytest.approx(55/105)
    assert daily.effective_weights[SECOND]["bitcoin"] == pytest.approx(0.5)
    assert daily.metrics["sharpe"] is None
    assert "110.25" in str(daily)


def test_calendar():
    start = date(2025, 12, 25)
    assert is_rebalance(FIRST, start, "weekly")
    assert is_rebalance(FIRST, start, "monthly")
    assert not is_rebalance(SECOND, start, "weekly")
    assert not is_rebalance(SECOND, start, "monthly")


def test_market_index():
    strategy = {"signal": "market_cap", "weighting": "market_cap",
                "max_weight": 0.78, "top_n": 2}
    result = run_backtest(dict(CONFIG, strategy=strategy))
    assert result.target_weights[FIRST] == pytest.approx({"bitcoin": 0.78, "ethereum": 0.22})
    assert result.target_weights[SECOND]["bitcoin"] == pytest.approx(0.75)


def test_thematic_and_momentum_use_only_previous_closes():
    config = dict(CONFIG, universe={"type": "thematic", "category": "example"},
                  strategy={"signal": "momentum", "period": 2, "top_n": 1})
    result = run_backtest(config)
    assert result.target_weights[FIRST] == {"bitcoin": 1}
    # Le 3 janvier, la hausse de l'ether le jour même est encore inconnue.
    assert result.target_weights[LAST] == {"bitcoin": 1}
    assert result.track_record[LAST] == pytest.approx(110)


def test_metrics_independent_calculation():
    values = [100, 110, 99]
    stats = compute_metrics(values, risk_free_rate=0.05)
    daily_vol = sqrt(0.02)
    assert stats == pytest.approx({
        "total_return": -0.01,
        "annualized_return": 0.99 ** (365/2) - 1,
        "annualized_volatility": daily_vol * sqrt(365),
        "sharpe": -(1.05 ** (1/365) - 1) / daily_vol * sqrt(365),
        "max_drawdown": -0.1,
    })
    assert compute_metrics([100])["annualized_return"] is None
    assert compute_metrics([100, 99])["annualized_volatility"] is None


def test_export(tmp_path):
    result = run_backtest(dict(CONFIG, initial_value=1000))
    result.export_csv(tmp_path)
    for name, count in (("metrics", 5), ("track_record", 3),
                        ("effective_weights", 6), ("target_weights", 6)):
        with (tmp_path / f"{name}.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == count
        if name == "track_record":
            assert float(rows[-1]["value"]) == pytest.approx(1102.5)
            assert float(rows[-1]["index"]) == pytest.approx(110.25)


@pytest.mark.parametrize("options", [
    {"start_date": "2027-01-01"}, {"end_date": "bad"}, {"source": "other"},
    {"risk_free_rate": -1}, {"initial_value": 0}, {"rebalance": "realtime"},
    {"universe": {"type": "thematic"}}, {"universe": {"type": "market", "assets": []}},
])
def test_validation(options):
    with pytest.raises(ConfigurationError):
        run_backtest(CONFIG | options)


def test_late_listing_and_missing_close(tmp_path):
    (tmp_path / "universe.csv").write_text("coin_id,symbol,category\na,AUSDT,defi\nb,BUSDT,\n")
    path = tmp_path / "prices.csv"
    rows = ("date,coin_id,close\n2025-12-31,a,10\n2026-01-01,a,10\n2026-01-01,b,10\n"
            "2026-01-02,a,12\n2026-01-02,b,10\n2026-01-03,a,12\n2026-01-03,b,20\n")
    path.write_text(rows)
    config = dict(CONFIG, data_dir=tmp_path, universe={"type": "market"})
    result = run_backtest(config)
    assert result.target_weights[FIRST] == {"a": 1}
    assert result.target_weights[SECOND] == {"a": 0.5, "b": 0.5}
    assert result.track_record[LAST] == pytest.approx(180)
    thematic = run_backtest(dict(config, universe={"type": "thematic", "category": "defi"}))
    assert thematic.track_record[LAST] == pytest.approx(120)
    path.write_text(rows.replace("2026-01-02,a,12\n", ""))
    with pytest.raises(DataError, match="2026-01-02"):
        run_backtest(config)


def test_insufficient_history():
    with pytest.raises(StrategyError, match="historique"):
        run_backtest(dict(CONFIG, strategy={"signal": "momentum", "period": 10}))


def test_same_day_shock_only_changes_next_selection(tmp_path):
    (tmp_path / "universe.csv").write_text("coin_id,symbol,category\na,AUSDT,\nb,BUSDT,\n")
    path = tmp_path / "prices.csv"
    rows = ("date,coin_id,close\n2025-12-30,a,10\n2025-12-30,b,10\n"
            "2025-12-31,a,11\n2025-12-31,b,10\n2026-01-01,a,12\n2026-01-01,b,10\n"
            "2026-01-02,a,12\n2026-01-02,b,10\n2026-01-03,a,12\n2026-01-03,b,10\n")
    config = dict(CONFIG, data_dir=tmp_path, universe={"type": "market"},
                  strategy={"signal": "momentum", "period": 1, "top_n": 1})
    path.write_text(rows)
    baseline = run_backtest(config)
    path.write_text(rows.replace("2026-01-01,b,10", "2026-01-01,b,100"))
    shock = run_backtest(config)
    assert baseline.target_weights[FIRST] == shock.target_weights[FIRST] == {"a": 1}
    assert baseline.target_weights[SECOND] == {"a": 1}
    assert shock.target_weights[SECOND] == {"b": 1}
    assert shock.track_record[SECOND] == pytest.approx(100)


def test_empty_series_is_a_data_error(tmp_path):
    (tmp_path / "universe.csv").write_text("coin_id,symbol,category\na,AUSDT,\n")
    (tmp_path / "prices.csv").write_text("date,coin_id,close\n")
    with pytest.raises(DataError, match="Aucune clôture"):
        run_backtest(dict(CONFIG, data_dir=tmp_path, universe={"type": "market"}))
