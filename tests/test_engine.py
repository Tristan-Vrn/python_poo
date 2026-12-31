import csv
from datetime import date, timedelta
from math import sqrt

import pytest

from backtesting import run_backtest
from backtesting.exceptions import DataError
from backtesting.results import compute_metrics, drawdowns
from backtesting.signals import Signal
from backtesting.strategy import SIGNALS
from main import CONFIG, STUDY_DATA, run_study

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


def test_market_index():
    strategy = {"signal": "market_cap", "weighting": "market_cap",
                "max_weight": 0.78, "top_n": 2}
    result = run_backtest(dict(CONFIG, strategy=strategy))
    assert result.target_weights[FIRST] == pytest.approx({"bitcoin": 0.78, "ethereum": 0.22})
    assert result.target_weights[SECOND]["bitcoin"] == pytest.approx(0.75)


def test_new_signal_on_a_theme_without_changing_engine(monkeypatch):
    class Reversal(Signal):
        lookback = 2

        def score(self, closes, cap):
            # Favoriser la plus forte baisse de la veille.
            return 1 - closes[-1] / closes[-2]

    monkeypatch.setitem(SIGNALS, "reversal", lambda period: Reversal())
    config = CONFIG | {
        "universe": {"type": "thematic", "category": "example"},
        "strategy": {"signal": "reversal", "top_n": 1, "weighting": "equal"},
    }
    result = run_backtest(config)
    # ETH a baissé de 101 à 100. Puis égalité à 0 % (BTC en premier), puis BTC monte.
    assert result.target_weights == {
        FIRST: {"ethereum": 1}, SECOND: {"bitcoin": 1}, LAST: {"ethereum": 1},
    }
    assert result.track_record[LAST] == pytest.approx(100)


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


def test_drawdowns_reset_at_each_new_peak():
    levels = [100, 90, 120, 90, 120, 130]
    assert drawdowns(levels) == pytest.approx([0, -0.10, 0, -0.25, 0, 0])
    assert compute_metrics(levels)["max_drawdown"] == pytest.approx(-0.25)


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


def test_study_on_archived_data():
    results = run_study()
    sizes = {"bitcoin": 1, "top10_cap": 10, "top10_equal": 10,
             "momentum": 5, "low_vol": 5, "defi": 6}
    assert results.keys() == sizes.keys()
    days = [date(2026, 3, 1) + timedelta(days=i) for i in range(275)]
    orders = [day for day in days if day.day == 1]
    for name, result in results.items():
        assert list(result.track_record) == list(result.effective_weights) == days
        assert result.track_record[days[0]] == 100
        assert list(result.target_weights) == (orders[:1] if name == "bitcoin" else orders)
        for day, weights in result.target_weights.items():
            assert len(weights) == sizes[name]
            assert result.effective_weights[day] == pytest.approx(weights)

    for day in orders:
        capped = results["top10_cap"].target_weights[day]
        equal = results["top10_equal"].target_weights[day]
        assert equal == pytest.approx({coin: 0.1 for coin in capped})
        assert max(capped.values()) <= 0.20 + 1e-12
        assert max(results["defi"].target_weights[day].values()) <= 0.30 + 1e-12

    # La référence se vérifie sans simuler de portefeuille : 100 × cours / cours initial.
    with (STUDY_DATA / "prices.csv").open() as stream:
        btc = {date.fromisoformat(r["date"]): float(r["close"])
               for r in csv.DictReader(stream) if r["coin_id"] == "bitcoin"}
    expected = {d: 100 * btc[d] / btc[days[0]] for d in days}
    assert results["bitcoin"].track_record == pytest.approx(expected)

    # Référence fixe : relancer le programme ne doit pas réécrire les valeurs attendues.
    returns = {name: round(100 * r.metrics["total_return"], 2) for name, r in results.items()}
    assert returns == {"bitcoin": -9.37, "top10_cap": -14.75, "top10_equal": -15.19,
                       "momentum": 41.72, "low_vol": -13.86, "defi": 10.59}
