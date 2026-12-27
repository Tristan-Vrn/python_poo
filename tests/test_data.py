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


def test_api_limits_and_errors(tmp_path, delays):
    api = APISource(tmp_path)
    today = datetime.now(UTC).date()
    with responses.RequestsMock() as http:
        with pytest.raises(DataError, match="365"):
            api.get_market_caps(["bitcoin"], today - timedelta(days=366), today)
        with pytest.raises(DataError, match="clôturées"):
            api.get_prices(["bitcoin"], today, today)
        http.get(TICKERS, json={"error": "quota"}, status=429)
        with pytest.raises(DataError, match="CoinGecko"):
            api.get_universe()
        http.get(TICKERS, json={"tickers": [BTC]})
        pairs = api.get_universe()
        http.get(BINANCE, status=503)
        with pytest.raises(DataError, match="Binance"):
            api.get_prices(pairs, today - timedelta(days=5), today - timedelta(days=1))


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


def test_ambiguous_pair_is_not_silently_overwritten(tmp_path, delays):
    with responses.RequestsMock() as http:
        http.get(TICKERS, json={"tickers": [BTC, dict(BTC, base="OTHER")]})
        with pytest.raises(DataError, match="ambiguë"):
            APISource(tmp_path).get_universe()


def test_client_error_is_a_package_exception(tmp_path, monkeypatch):
    def unavailable(**kwargs):
        raise RuntimeError("Client indisponible")

    monkeypatch.setattr("binance.client.Client", unavailable)
    with pytest.raises(DataError, match="Initialisation"):
        APISource(tmp_path)


def test_caps_cannot_be_substituted_by_a_future_value(tmp_path):
    (tmp_path / "universe.csv").write_text("coin_id,symbol,category\nbitcoin,BTCUSDT,\n")
    (tmp_path / "prices.csv").write_text(
        "date,coin_id,close\n2025-12-31,bitcoin,1\n2026-01-01,bitcoin,1\n")
    (tmp_path / "market_caps.csv").write_text("date,coin_id,market_cap\n2026-01-01,bitcoin,5\n")
    with pytest.raises(DataError, match="Capitalisation"):
        run_backtest(dict(CONFIG, universe={"type": "market"}, data_dir=tmp_path,
                          strategy={"signal": "market_cap"}, end_date="2026-01-01"))


@pytest.mark.parametrize("data", [
    "missing,columns\n",
    "date,coin_id,close,close\n2026-01-01,bitcoin,10,20\n",
    "date,coin_id,close,source\n2026-01-01,bitcoin,10\n",
    "date,coin_id,close\n2026-01-01,bitcoin,-1\n",
    "date,coin_id,close\n2026-01-01,bitcoin,nan\n",
    "date,coin_id,close\n2026-01-01,bitcoin,10\n2026-01-01,bitcoin,11\n",
])
def test_bad_csv(tmp_path, data):
    source = CSVSource(tmp_path)
    day = date(2026, 1, 1)
    with pytest.raises(DataError):
        source.get_universe()
    (tmp_path / "prices.csv").write_text(data)
    with pytest.raises(DataError):
        source.get_prices(["bitcoin"], day, day)


def test_shared_rate_limit(tmp_path, delays):
    first, second = APISource(tmp_path), APISource(tmp_path)
    first._request(str, 1)
    second._request(str, 2)
    assert len(delays) == 1 and 11 < delays[0] <= 12


def test_partial_download_is_not_published_and_can_be_retried(tmp_path, delays):
    folder = tmp_path / "study"
    day = datetime.now(UTC).date() - timedelta(days=2)
    previous = midnight(day - timedelta(days=1)) * 1000
    config = dict(CONFIG, source="api", data_dir=folder, start_date=str(day), end_date=str(day),
                  universe={"type": "market", "assets": ["bitcoin"]},
                  strategy={"signal": "market_cap"})
    with responses.RequestsMock() as http:
        http.get(TICKERS, json={"tickers": [BTC]})
        http.get(BINANCE, json=[[previous, 0, 0, 0, 10], [previous + 86400000, 0, 0, 0, 11]])
        caps_url = CG + "/coins/bitcoin/market_chart/range"
        http.get(caps_url, json={"market_caps": []})
        http.get(caps_url, json={"market_caps": [[previous, 100]]})
        with pytest.raises(DataError, match="Capitalisation"):
            run_backtest(config)
        assert not list(tmp_path.iterdir())
        result = run_backtest(config)
        assert result.data_dir == folder
        assert run_backtest(dict(config, source="csv")) == result
        with pytest.raises(DataError, match="non vide"):
            run_backtest(config)
        assert run_backtest(dict(config, source="csv")) == result


def test_common_market_snapshot_and_late_binance_listing(tmp_path, delays, monkeypatch):
    from binance.client import Client

    start = datetime.now(UTC).date() - timedelta(days=3)
    listing = midnight(start) * 1000

    def candles(self, symbol, interval, begin, end):
        first = begin if symbol == "BTCUSDT" else listing
        return [[stamp, 0, 0, 0, 10] for stamp in range(first, end, 86400000)]

    monkeypatch.setattr(Client, "get_historical_klines", candles)
    config = dict(CONFIG, data_dir=tmp_path, source="api", start_date=str(start),
                  end_date=str(start + timedelta(days=1)),
                  universe={"type": "market", "tag_category": "example", "strict_history": True})
    with responses.RequestsMock() as http:
        http.get(CG + "/coins/categories/list", json=[{"category_id": "example"}])
        http.get(CG + "/coins/markets", json=[{"id": "bitcoin"}])
        http.get(TICKERS, json={"tickers": [BTC, dict(BTC, base="ETH", coin_id="ethereum")]})
        http.get(BINANCE, json=[[listing]])
        market = run_backtest(config)
    assert market.target_weights[start] == {"bitcoin": 1}
    assert market.target_weights[start + timedelta(days=1)] == {"bitcoin": 0.5, "ethereum": 0.5}
    replay = dict(config, source="csv")
    assert run_backtest(replay) == market
    theme = run_backtest(dict(replay, universe={"type": "thematic", "category": "example"}))
    assert all(weights == {"bitcoin": 1} for weights in theme.target_weights.values())


def test_api_detects_missing_first_candle(tmp_path, delays, monkeypatch):
    source = APISource(tmp_path)
    start = date(2026, 1, 1)
    monkeypatch.setattr(source.binance, "get_historical_klines", lambda *args: [])
    with responses.RequestsMock() as http:
        http.get(TICKERS, json={"tickers": [BTC]})
        http.get(BINANCE, json=[[midnight(start - timedelta(days=1)) * 1000]])
        with pytest.raises(DataError, match="Clôture manquante"):
            source.get_prices(source.get_universe(), start, start)
