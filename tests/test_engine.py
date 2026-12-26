import csv
from datetime import date, timedelta
from math import sqrt

import pytest

from backtesting import run_backtest
from backtesting.data import DataSource
from backtesting.engine import BacktestEngine, is_rebalance
from backtesting.exceptions import ConfigurationError, DataError, StrategyError
from backtesting.results import compute_metrics
from backtesting.strategy import build_strategy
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


def test_constant_growth_and_extreme_annualization():
    stats = compute_metrics([100 * 1.01 ** day for day in range(5)])
    assert stats["annualized_volatility"] == 0
    assert stats["sharpe"] is None
    assert compute_metrics([100, 100, 100.000001])["annualized_volatility"] > 0
    extreme = compute_metrics([100, 1000])
    assert extreme["annualized_return"] is None
    assert extreme["total_return"] == 9
    assert extreme["max_drawdown"] == 0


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
    assert result.unverified_listings == ("b",)
    assert "non vérifié : b" in str(result)
    with pytest.raises(DataError, match="non vérifié"):
        run_backtest(dict(config, universe={"type": "market", "strict_history": True}))
    assert result.target_weights[FIRST] == {"a": 1}
    assert result.target_weights[SECOND] == {"a": 0.5, "b": 0.5}
    assert result.track_record[LAST] == pytest.approx(180)
    thematic = run_backtest(dict(config, universe={"type": "thematic", "category": "defi"}))
    assert thematic.track_record[LAST] == pytest.approx(120)
    path.write_text(rows.replace("2026-01-02,a,12\n", ""))
    with pytest.raises(DataError, match="2026-01-02"):
        run_backtest(config)
    # La donnée plus ancienne est hors fenêtre et en fin de fichier.
    path.write_text(rows + "2025-12-30,b,10\n")
    with pytest.raises(DataError, match="b le 2025-12-31"):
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


def test_prior_snapshot_and_listing_after_end(tmp_path):
    config = dict(CONFIG, data_dir=tmp_path, end_date=str(FIRST),
                  universe={"type": "market", "require_prior_snapshot": True})
    path = tmp_path / "universe.csv"
    header = "coin_id,symbol,category,snapshot_date,listed_on\n"
    for stamp in ("", "2026-01-01", "2026-01-02"):
        path.write_text(header + f"a,AUSDT,,{stamp},\n")
        with pytest.raises(DataError, match="photographie"):
            run_backtest(config)
    path.write_text(header + "a,AUSDT,,2025-12-30,\nb,BUSDT,,2025-12-30,2026-01-02\n")
    (tmp_path / "prices.csv").write_text(
        "date,coin_id,close\n2025-12-31,a,10\n2026-01-01,a,11\n")
    result = run_backtest(config)
    assert result.snapshot_date == date(2025, 12, 30)
    assert result.target_weights[FIRST] == {"a": 1}
    path.write_text(header + "a,AUSDT,,2025-12-30,\nb,BUSDT,,2025-12-30,2025-12-31\n")
    with pytest.raises(DataError, match="b le 2025-12-31"):
        run_backtest(config)


def test_in_memory_source_needs_no_directory():
    class MemorySource(DataSource):
        def get_universe(self, category=None, assets=None):
            return {"a": "AUSDT"}

        def get_prices(self, assets, start, end):
            return {start: {"a": 1}, FIRST: {"a": 1}, SECOND: {"a": 10}}

        def get_market_caps(self, assets, start, end):
            pytest.fail("Aucune capitalisation nécessaire")

    engine = BacktestEngine(MemorySource(), build_strategy({}))
    result = engine.run(FIRST, SECOND, {}, "once", 100, 0)
    assert result.data_dir is None
    assert result.track_record[SECOND] == 1000
    assert "hors plage" in str(result)


def test_monthly_top_ten_uses_same_members_and_previous_caps(tmp_path):
    assets = [f"coin{i:02}" for i in range(11)]
    (tmp_path / "universe.csv").write_text("coin_id,symbol,category\n" + "".join(
        f"{a},{a.upper()}USDT,\n" for a in assets))
    start = date(2026, 1, 31)
    end = date(2026, 2, 1)
    days = [start + timedelta(days=i) for i in range(-31, 2)]
    (tmp_path / "prices.csv").write_text("date,coin_id,close\n" + "".join(
        f"{day},{a},10\n" for day in days for a in assets))
    # Le dernier actif passe de la première à la dernière place le 31 janvier.
    with (tmp_path / "market_caps.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["date", "coin_id", "market_cap"])
        for day, order in [(start - timedelta(days=1), assets), (start, assets[::-1])]:
            for rank, asset in enumerate(order, 1):
                writer.writerow([day, asset, 1000 if rank == 11 else rank])
    config = dict(CONFIG, data_dir=tmp_path, start_date=str(start), end_date=str(end),
                  universe={"type": "market", "strict_history": True}, rebalance="monthly")
    selection = {"signal": "market_cap", "top_n": 10, "min_history": 31}
    equal = run_backtest(dict(config, strategy=selection | {"weighting": "equal"}))
    capped_strategy = selection | {"weighting": "market_cap", "max_weight": 0.2}
    capped = run_backtest(dict(config, strategy=capped_strategy))
    for day, members in [(start, assets[1:]), (end, assets[:-1])]:
        weights = capped.target_weights[day]
        assert set(weights) == set(equal.target_weights[day]) == set(members)
        assert max(weights.values()) == pytest.approx(0.2)
        assert sum(weights.values()) == pytest.approx(1)
        assert all(w == pytest.approx(0.1) for w in equal.target_weights[day].values())
