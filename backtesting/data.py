"""Sources de données. Chaque série associe une date UTC à {coin_id: valeur}."""

import csv
import time
from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import UTC, date, datetime, time as day_time, timedelta
from functools import wraps
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from .exceptions import DataError


class DataSource(ABC):
    # Une source en mémoire n'a pas nécessairement de dossier ni de date de collecte.
    directory = None
    snapshot_date: date | None = None
    unverified_listings: tuple[str, ...] = ()

    def __init__(self):
        self.listed_on = {}

    @abstractmethod
    def get_universe(self, category=None, assets=None):
        """Associe les identifiants CoinGecko aux paires Binance USDT."""

    @abstractmethod
    def get_prices(self, assets, start, end):
        """Clôtures journalières incluses entre start et end."""

    @abstractmethod
    def get_market_caps(self, assets, start, end):
        """Capitalisations historiques en USD."""

    def _check_price_starts(self, prices, first_seen, start, end):
        uncertain = []
        for asset, listing in self.listed_on.items():
            if asset in first_seen and first_seen[asset] < listing:
                raise DataError(f"Clôture antérieure à la cotation de {asset}.")
            expected = max(start, listing)
            if expected <= end and asset not in prices.get(expected, {}):
                raise DataError(f"Clôture manquante pour {asset} le {expected}.")
        for asset, first in first_seen.items():
            if asset in self.listed_on:
                continue
            # Un cours plus ancien prouve que la paire cotait déjà au début de la fenêtre.
            if first < start and asset not in prices.get(start, {}):
                raise DataError(f"Clôture manquante pour {asset} le {start}.")
            if first > start:
                uncertain.append(asset)
        self.unverified_listings = tuple(sorted(uncertain))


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
    directory: Path

    def __init__(self, directory):
        super().__init__()
        self.directory = Path(directory)

    def _rows(self, name, columns):
        path = self.directory / f"{name}.csv"
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, strict=True)
                header = reader.fieldnames or []
                # DictReader garderait en silence la dernière valeur d'un champ répété.
                if len(header) != len(set(header)):
                    raise DataError(f"Colonnes dupliquées dans {path}.")
                if not set(columns).issubset(header):
                    raise DataError(f"Colonnes requises dans {path} : {columns}.")
                for row in reader:
                    if None in row or None in row.values():
                        raise DataError(f"Ligne {reader.line_num} invalide dans {path}.")
                    yield row
        except (OSError, UnicodeError, csv.Error) as exc:
            raise DataError(f"Lecture impossible de {path} : {exc}") from exc

    def get_universe(self, category=None, assets=None):
        pairs = {}
        self.listed_on.clear()
        snapshots = set()
        for row in self._rows("universe", ("coin_id", "symbol", "category")):
            asset, symbol = row["coin_id"], row["symbol"]
            if category and category not in row["category"].split("|"):
                continue
            if assets and asset not in assets:
                continue
            if not asset.strip() or not symbol.endswith("USDT") or symbol == "USDT" or asset in pairs:
                raise DataError(f"Paire invalide ou dupliquée pour {asset}.")
            try:
                stamp = row.get("snapshot_date")
                snapshots.add(date.fromisoformat(stamp) if stamp else None)
                if row.get("listed_on"):
                    self.listed_on[asset] = date.fromisoformat(row["listed_on"])
            except ValueError as exc:
                raise DataError(f"Date d'univers invalide pour {asset}.") from exc
            pairs[asset] = symbol
        if len(snapshots) > 1:
            raise DataError("Les actifs ne proviennent pas de la même photographie.")
        self.snapshot_date = snapshots.pop() if snapshots else None
        return check_universe(pairs, assets)

    def _series(self, name, field, assets, start, end):
        result = {}
        first_seen = {}
        for row in self._rows(name, ("date", "coin_id", field)):
            asset = row["coin_id"]
            if asset not in assets:
                continue
            try:
                day = date.fromisoformat(row["date"])
                if name == "prices" and day <= end:
                    first_seen[asset] = min(day, first_seen.get(asset, day))
                if not start <= day <= end:
                    continue
                values = result.setdefault(day, {})
                if asset in values:
                    raise DataError(f"Doublon dans {name} pour {asset} le {day}.")
                values[asset] = positive(row[field])
            except ValueError as exc:
                raise DataError(f"Date ou valeur invalide dans {name} pour {asset}.") from exc
        if name == "prices":
            self._check_price_starts(result, first_seen, start, end)
        return result

    def get_prices(self, assets, start, end):
        return self._series("prices", "close", assets, start, end)

    def get_market_caps(self, assets, start, end):
        return self._series("market_caps", "market_cap", assets, start, end)


def rate_limited(calls_per_minute):
    """Un seul budget CoinGecko pour les instances du processus."""
    def decorate(method):
        lock = Lock()
        next_request = 0

        @wraps(method)
        def wrapper(self, *args, **kwargs):
            nonlocal next_request
            with lock:
                delay = next_request - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                next_request = time.monotonic() + 60 / calls_per_minute
            return method(self, *args, **kwargs)
        return wrapper
    return decorate


def midnight(day):
    return int(datetime.combine(day, day_time.min, UTC).timestamp())


def check_api_dates(end, cap_start=None):
    """Vérifier les bornes avant de consommer le quota de la collecte."""
    now = datetime.now(UTC)
    if cap_start is not None and midnight(cap_start) < (now - timedelta(days=365)).timestamp():
        raise DataError("Historique CoinGecko limité aux 365 derniers jours.")
    if end >= now.date():
        raise DataError("Les API exigent des journées UTC entièrement clôturées.")


class APISource(DataSource):
    """Un répertoire neuf par collecte, relisible ensuite par CSVSource."""

    directory: Path

    def __init__(self, directory, tag_category=None):
        from binance.client import Client
        from pycoingecko import CoinGeckoAPI

        super().__init__()
        self.directory = Path(directory)
        self.tag_category = tag_category
        self._categories = {}
        try:
            self.gecko = CoinGeckoAPI(retries=0)
            self.gecko.request_timeout = 20
            self.binance = Client(ping=False, requests_params={"timeout": 20})
        except Exception as exc:
            raise DataError("Initialisation des clients CoinGecko et Binance impossible.") from exc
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
        theme = category or self.tag_category
        members = set()
        try:
            if theme:
                categories = self._request(self.gecko.get_coins_categories_list)
                if theme not in {row["category_id"] for row in categories}:
                    raise DataError(f"Thème CoinGecko inconnu : {theme}.")
                rows = self._pages(self.gecko.get_coins_markets, "usd",
                                   category=theme, per_page=250, size=250)
                members = {row["id"] for row in rows}
                if not members:
                    raise DataError(f"Thème vide : {theme}.")
                if category:
                    wanted = members
            tickers = self._pages(self.gecko.get_exchanges_tickers_by_id, "binance",
                                  size=100, key="tickers")
            for row in tickers:
                asset = row.get("coin_id")
                if not asset or row["target"] != "USDT" or (wanted and asset not in wanted):
                    continue
                symbol = row["base"] + "USDT"
                if not row["base"] or (asset in pairs and pairs[asset] != symbol):
                    raise DataError(f"Paire Binance absente ou ambiguë pour {asset}.")
                pairs[asset] = symbol
                if wanted and wanted == pairs.keys():
                    break
        except DataError:
            raise
        except Exception as exc:
            raise DataError("Impossible de récupérer l'univers CoinGecko.") from exc
        self._pairs = check_universe(pairs, assets)
        if theme and not members.intersection(self._pairs):
            raise DataError(f"Aucun membre du thème {theme} dans l'univers demandé.")
        self.snapshot_date = datetime.now(UTC).date()
        self._categories = {a: theme if a in members else "" for a in self._pairs}
        return self._pairs

    def get_prices(self, assets, start, end):
        check_api_dates(end)
        prices = {}
        first_seen = {}
        self.listed_on.clear()
        for asset in assets:
            try:
                candles = self.binance.get_historical_klines(
                    self._pairs[asset], "1d", midnight(start) * 1000,
                    (midnight(end) + 86400) * 1000 - 1,
                )
                for candle in candles:
                    day = datetime.fromtimestamp(candle[0] / 1000, UTC).date()
                    if start <= day <= end:
                        if asset in prices.get(day, {}):
                            raise DataError(f"Doublon Binance pour {asset} le {day}.")
                        prices.setdefault(day, {})[asset] = positive(candle[4])
                        first_seen[asset] = min(day, first_seen.get(asset, day))
                if asset not in prices.get(start, {}):
                    # Vérifier la première bougie de la paire, pas la création du token.
                    earliest = self.binance.get_klines(symbol=self._pairs[asset], interval="1d",
                                                       startTime=0, limit=1)
                    self.listed_on[asset] = datetime.fromtimestamp(earliest[0][0] / 1000, UTC).date()
            except DataError:
                raise
            except Exception as exc:
                raise DataError(f"Erreur de clôture Binance pour {asset}.") from exc
        self._check_price_starts(prices, first_seen, start, end)
        self._save("universe", ("coin_id", "symbol", "category", "snapshot_date", "listed_on"),
                   ((a, pair, self._categories[a], self.snapshot_date, self.listed_on.get(a))
                    for a, pair in self._pairs.items()))
        self._save_series("prices", "close", prices)
        return prices

    def get_market_caps(self, assets, start, end):
        check_api_dates(end, start)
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


@contextmanager
def api_collection(directory, tag_category=None):
    """Ne publier les CSV qu'après une simulation intégralement réussie."""
    folder = Path(directory)
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
        if folder.exists() and any(folder.iterdir()):
            raise DataError(f"Dossier non vide : {folder}. Choisir un dossier neuf.")
        # Sur le même disque, le renommage publie tous les fichiers en une opération.
        with TemporaryDirectory(dir=folder.parent, prefix=".collecte-") as temp:
            yield APISource(temp, tag_category)
            Path(temp).rename(folder)
    except OSError as exc:
        raise DataError(f"Impossible de publier la collecte dans {folder}.") from exc
