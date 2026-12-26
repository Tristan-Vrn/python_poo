"""Sources de données. Chaque série associe une date UTC à {coin_id: valeur}."""

import csv
import time
from abc import ABC, abstractmethod
from datetime import UTC, date, datetime, time as day_time, timedelta
from functools import wraps
from math import isfinite
from pathlib import Path

from .exceptions import DataError


class DataSource(ABC):
    @abstractmethod
    def get_universe(self, category=None, assets=None):
        """Associe les identifiants CoinGecko aux paires Binance USDT."""

    @abstractmethod
    def get_prices(self, assets, start, end):
        """Clôtures journalières incluses entre start et end."""

    @abstractmethod
    def get_market_caps(self, assets, start, end):
        """Capitalisations historiques en USD."""


def positive(value):
    number = float(value)
    if not isfinite(number) or number <= 0:
        raise DataError(f"Valeur financière invalide : {value!r}.")
    return number


def check_universe(pairs, assets):
    if assets:
        missing = set(assets) - pairs.keys()
        if missing:
            raise DataError(f"Paires USDT introuvables pour {sorted(missing)}.")
    if not pairs:
        raise DataError("Univers vide.")
    if len(set(pairs.values())) != len(pairs):
        raise DataError("Une même paire est associée à plusieurs identifiants.")
    return dict(sorted(pairs.items()))


class CSVSource(DataSource):
    def __init__(self, directory):
        self.directory = Path(directory)

    def _rows(self, name, columns):
        path = self.directory / f"{name}.csv"
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, strict=True)
                if not set(columns).issubset(reader.fieldnames or []):
                    raise DataError(f"Colonnes requises dans {path} : {columns}.")
                for row in reader:
                    if None in row or any(row[c] is None for c in columns):
                        raise DataError(f"Ligne {reader.line_num} invalide dans {path}.")
                    yield row
        except (OSError, UnicodeError, csv.Error) as exc:
            raise DataError(f"Lecture impossible de {path} : {exc}") from exc

    def get_universe(self, category=None, assets=None):
        pairs = {}
        for row in self._rows("universe", ("coin_id", "symbol", "category")):
            asset, symbol = row["coin_id"], row["symbol"]
            if category and category not in row["category"].split("|"):
                continue
            if assets and asset not in assets:
                continue
            if not asset or not symbol.endswith("USDT") or asset in pairs:
                raise DataError(f"Paire invalide ou dupliquée pour {asset}.")
            pairs[asset] = symbol
        return check_universe(pairs, assets)

    def _series(self, name, field, assets, start, end):
        result = {}
        for row in self._rows(name, ("date", "coin_id", field)):
            asset = row["coin_id"]
            if asset not in assets:
                continue
            try:
                day = date.fromisoformat(row["date"])
                if not start <= day <= end:
                    continue
                values = result.setdefault(day, {})
                if asset in values:
                    raise DataError(f"Doublon dans {name} pour {asset} le {day}.")
                values[asset] = positive(row[field])
            except ValueError as exc:
                raise DataError(f"Date ou valeur invalide dans {name} pour {asset}.") from exc
        return result

    def get_prices(self, assets, start, end):
        return self._series("prices", "close", assets, start, end)

    def get_market_caps(self, assets, start, end):
        return self._series("market_caps", "market_cap", assets, start, end)


def rate_limited(calls_per_minute):
    """Espace les départs de requêtes CoinGecko d'une même source."""
    def decorate(method):
        @wraps(method)
        def wrapper(self, *args, **kwargs):
            delay = self._next_request - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._next_request = time.monotonic() + 60 / calls_per_minute
            return method(self, *args, **kwargs)
        return wrapper
    return decorate


def midnight(day):
    return int(datetime.combine(day, day_time.min, UTC).timestamp())


class APISource(DataSource):
    """Un répertoire neuf par collecte, relisible ensuite par CSVSource."""

    def __init__(self, directory):
        from binance.client import Client
        from pycoingecko import CoinGeckoAPI

        self.directory = Path(directory)
        self._next_request = 0
        self.gecko = CoinGeckoAPI(retries=0)
        self.gecko.request_timeout = 20
        self.binance = Client(ping=False, requests_params={"timeout": 20})
        self._pairs = {}

    @rate_limited(5)
    def _request(self, method, *args, **kwargs):
        return method(*args, **kwargs)

    def _pages(self, method, *args, size, key=None, **kwargs):
        page = 1
        previous = None
        while True:
            response = self._request(method, *args, page=page, **kwargs)
            rows = response[key] if key else response
            if not isinstance(rows, list) or rows == previous:
                raise DataError("Pagination CoinGecko invalide.")
            yield from rows
            if len(rows) < size:
                break
            previous = rows
            page += 1

    def _save(self, name, columns, rows):
        path = self.directory / f"{name}.csv"
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(columns)
                writer.writerows(rows)
        except OSError as exc:
            raise DataError(f"Écriture impossible de {path}. Choisir un dossier neuf.") from exc

    def _save_series(self, name, field, series):
        self._save(name, ("date", "coin_id", field),
                   ((day, asset, value) for day, values in sorted(series.items())
                    for asset, value in sorted(values.items())))

    def get_universe(self, category=None, assets=None):
        wanted = set(assets or [])
        pairs = {}
        try:
            if category:
                categories = self._request(self.gecko.get_coins_categories_list)
                if category not in {row["category_id"] for row in categories}:
                    raise DataError(f"Thème CoinGecko inconnu : {category}.")
                members = self._pages(self.gecko.get_coins_markets, "usd",
                                      category=category, per_page=250, size=250)
                wanted = {row["id"] for row in members}
                if not wanted:
                    raise DataError(f"Thème vide : {category}.")
            tickers = self._pages(self.gecko.get_exchanges_tickers_by_id, "binance",
                                  size=100, key="tickers")
            for row in tickers:
                asset = row.get("coin_id")
                if not asset or row["target"] != "USDT" or (wanted and asset not in wanted):
                    continue
                pairs[asset] = row["base"] + "USDT"
                if wanted and wanted == pairs.keys():
                    break
        except DataError:
            raise
        except Exception as exc:
            raise DataError("Impossible de récupérer l'univers CoinGecko.") from exc
        self._pairs = check_universe(pairs, assets)
        self._save("universe", ("coin_id", "symbol", "category"),
                   ((asset, symbol, category or "") for asset, symbol in self._pairs.items()))
        return self._pairs

    def get_prices(self, assets, start, end):
        if end >= datetime.now(UTC).date():
            raise DataError("Binance exige des journées UTC entièrement clôturées.")
        prices = {}
        for asset in assets:
            try:
                candles = self.binance.get_historical_klines(
                    self._pairs[asset], "1d", midnight(start) * 1000,
                    (midnight(end) + 86400) * 1000 - 1,
                )
                for candle in candles:
                    day = datetime.fromtimestamp(candle[0] / 1000, UTC).date()
                    if start <= day <= end:
                        prices.setdefault(day, {})[asset] = positive(candle[4])
            except Exception as exc:
                raise DataError(f"Erreur de clôture Binance pour {asset}.") from exc
        self._save_series("prices", "close", prices)
        return prices

    def get_market_caps(self, assets, start, end):
        if midnight(start) < (datetime.now(UTC) - timedelta(days=365)).timestamp():
            raise DataError("Historique CoinGecko limité aux 365 derniers jours.")
        caps = {}
        for asset in assets:
            try:
                data = self._request(self.gecko.get_coin_market_chart_range_by_id,
                                     asset, "usd", midnight(start), midnight(end) + 86399)
                # Retenir la dernière observation disponible de chaque jour UTC.
                for timestamp, value in sorted(data["market_caps"]):
                    day = datetime.fromtimestamp(timestamp / 1000, UTC).date()
                    if start <= day <= end:
                        caps.setdefault(day, {})[asset] = positive(value)
            except Exception as exc:
                raise DataError(f"Erreur de capitalisation CoinGecko pour {asset}.") from exc
        self._save_series("market_caps", "market_cap", caps)
        return caps
