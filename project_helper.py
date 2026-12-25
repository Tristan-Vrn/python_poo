"""
pip install pytest responses
pip install -U pycoingecko
pip install python-binance


package documentation: https://pypi.org/project/pycoingecko/
https://python-binance.readthedocs.io/en/latest/overview.html

"""
from datetime import datetime

from pycoingecko import CoinGeckoAPI
from binance.client import Client


if __name__ == "__main__":
    coin_gecko_api = CoinGeckoAPI()

    start_date = int(datetime(2026, 3, 30).timestamp())
    end_date = int(datetime(2026, 9, 29).timestamp())
    id_exchange = 'binance'
    reference_fiat_currency = "usd"
    id_coin = 'bitcoin'

    data_exchange = coin_gecko_api.get_exchanges_tickers_by_id(id_exchange)['tickers']
    data_coin = coin_gecko_api.get_coin_by_id(id_coin)
    tag_for_coin =data_coin['categories']
    data_coin_historical = coin_gecko_api.get_coin_market_chart_range_by_id(id_coin,
                                                                            reference_fiat_currency,
                                                                            start_date, end_date)

    binance_client = Client()

    ticker_list = [_data['base'] + _data['target'] for _data in data_exchange]  # getting coin tickers

    # Tickers are built to retrieve the price of a cryptocurrency pair. For example, BTCUSDT retrieves the price of BTC
    # vs USDT and ETHEUR the price of ETH against EUR. Cryptocurrencies are always quoted in pairs. If you wish to
    # retrieve all cryptocurrencies in a single instance (i.e., against one reference currency), you need to filter
    # the date_exchange list based on the target attribute. You can take a stablecoin like USDT or BUSD as the
    # reference (i.e., target).

    start_date_str = "1 Jan, 2018"
    end_date_str = "1 Jan, 2023"
    result_binance = []
    for k_line in binance_client.get_historical_klines_generator(symbol=ticker_list[0], interval=Client.KLINE_INTERVAL_1DAY,
                                                                 start_str=start_date_str, end_str=end_date_str):
        result_binance.append(k_line)

    end = True
