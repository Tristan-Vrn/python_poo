from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
import responses

from backtesting import run_backtest
from backtesting.data import APISource, CSVSource, midnight, rate_limited
from backtesting.exceptions import DataError
from main import CONFIG

CG = "https://api.coingecko.com/api/v3"
BINANCE = "https://api.binance.com/api/v3/klines"
TICKERS = CG + "/exchanges/binance/tickers"
BTC = {"coin_id": "bitcoin", "base": "BTC", "target": "USDT"}


@pytest.fixture
def delays(monkeypatch):
    waits = []
    # Chaque test démarre avec un budget neuf, partagé par ses instances.
    monkeypatch.setattr(APISource, "_request", rate_limited(5)(APISource._request.__wrapped__))
    monkeypatch.setattr("backtesting.data.time.sleep", waits.append)
    return waits


def test_api_thematic_replay_and_rate_limit(tmp_path, delays):
    end = datetime.now(UTC).date() - timedelta(days=2)
    start = end - timedelta(days=1)
    first = midnight(start - timedelta(days=1)) * 1000
    candles = [[first + i * 86400000, "0", "0", "0", price]
               for i, price in enumerate(["9", "10", "11"])]
    config = dict(CONFIG, start_date=str(start), end_date=str(end), data_dir=tmp_path,
                  universe={"type": "thematic", "category": "defi"},
                  strategy={"signal": "market_cap", "weighting": "equal", "top_n": 1})
    with responses.RequestsMock() as http:
        http.get(CG + "/coins/categories/list", json=[{"category_id": "defi"}])
        http.get(CG + "/coins/markets", json=[{"id": "bitcoin", "market_cap": 999}])
        http.get(TICKERS, json={"tickers": [dict(BTC, target="EUR")] * 100})
        http.get(TICKERS, json={"tickers": [dict(BTC, coin_id="other"), BTC]})
        http.get(BINANCE, json=candles[:1])
        http.get(BINANCE, json=candles)
        http.get(CG + "/coins/bitcoin/market_chart/range", json={
            "market_caps": [[first, 90], [first + 1000, 100], [first + 86400000, 120]]
        })
        live = run_backtest(dict(config, source="api"))
        assert len(delays) == 4 and all(11 < wait <= 12 for wait in delays)
        queries = [parse_qs(urlsplit(str(call.request.url)).query) for call in http.calls]
        assert queries[1]["category"] == ["defi"]
        assert queries[3]["page"] == ["2"]
        assert queries[5]["symbol"] == ["BTCUSDT"]
        assert queries[5]["interval"] == ["1d"]
        assert queries[6]["to"] == [str(midnight(end) - 1)]
        assert run_backtest(config) == live
    assert live.track_record[end] == pytest.approx(110)
    assert live.target_weights[start] == {"bitcoin": 1}
    assert live.snapshot_date == datetime.now(UTC).date()
    assert "survivance" in str(live)
    previous = start - timedelta(days=1)
    caps = CSVSource(tmp_path).get_market_caps(["bitcoin"], previous, start)
    assert caps[previous]["bitcoin"] == 100


def test_invalid_api_dates_do_not_consume_quota(tmp_path):
    today = datetime.now(UTC).date()
    start = today - timedelta(days=366)
    config = CONFIG | {"source": "api", "data_dir": tmp_path, "start_date": str(start),
                       "end_date": str(today - timedelta(days=1)),
                       "strategy": {"signal": "market_cap", "weighting": "equal"}}
    with responses.RequestsMock() as http:
        with pytest.raises(DataError, match="365"):
            run_backtest(config)
        with pytest.raises(DataError, match="clôturées"):
            run_backtest(config | {"strategy": {}, "end_date": str(today)})
        assert not http.calls
    assert not list(tmp_path.iterdir())


def test_caps_cannot_be_substituted_by_a_future_value(tmp_path):
    (tmp_path / "universe.csv").write_text("coin_id,symbol,category\nbitcoin,BTCUSDT,\n")
    (tmp_path / "prices.csv").write_text(
        "date,coin_id,close\n2025-12-31,bitcoin,1\n2026-01-01,bitcoin,1\n")
    (tmp_path / "market_caps.csv").write_text("date,coin_id,market_cap\n2026-01-01,bitcoin,5\n")
    with pytest.raises(DataError, match="Capitalisation"):
        run_backtest(dict(CONFIG, universe={"type": "market"}, data_dir=tmp_path,
                          strategy={"signal": "market_cap"}, end_date="2026-01-01"))


def test_api_error(tmp_path, delays):
    with responses.RequestsMock() as http:
        http.get(TICKERS, json={"error": "quota"}, status=429)
        with pytest.raises(DataError, match="CoinGecko"):
            APISource(tmp_path).get_universe()


def test_late_listing_and_missing_close(tmp_path):
    (tmp_path / "universe.csv").write_text("coin_id,symbol,category\na,AUSDT,defi\nb,BUSDT,\n")
    path = tmp_path / "prices.csv"
    rows = ("date,coin_id,close\n2025-12-31,a,10\n2026-01-01,a,10\n2026-01-01,b,10\n"
            "2026-01-02,a,12\n2026-01-02,b,10\n2026-01-03,a,12\n2026-01-03,b,20\n")
    path.write_text(rows)
    config = dict(CONFIG, data_dir=tmp_path, universe={"type": "market"})
    result = run_backtest(config)
    # Il faut une clôture antérieure pour entrer dans le portefeuille.
    assert result.target_weights[date(2026, 1, 1)] == {"a": 1}
    assert result.target_weights[date(2026, 1, 2)] == {"a": 0.5, "b": 0.5}
    thematic = run_backtest(dict(config, universe={"type": "thematic", "category": "defi"}))
    assert thematic.track_record[date(2026, 1, 3)] == pytest.approx(120)
    path.write_text(rows.replace("2026-01-02,a,12\n", ""))
    with pytest.raises(DataError, match="2026-01-02"):
        run_backtest(config)
