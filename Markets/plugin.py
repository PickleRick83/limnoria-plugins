###
# Copyright (c) 2017 Rusty Bower
# Copyright (c) 2020 Valentin Lorentz
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
#
###

import re
import requests
import yfinance as yf
import time
import threading
import math

from supybot import ircutils, callbacks
from supybot.commands import *
try:
    from supybot.i18n import PluginInternationalization
    _ = PluginInternationalization('Markets')
except ImportError:
    # Placeholder that allows to run the plugin on a bot
    # without the i18n module
    _ = lambda x: x

class Markets(callbacks.Plugin):
    """Provides access to stocks data"""
    threaded = True


    # SystemHalt market index support
    _index_symbols = {
        'YM=F': ('DJI Futures (YM)', 'YM=F'),
        'NQ=F': ('NDQ Futures (NQ)', 'NQ=F'),
        'ES=F': ('SPX Futures (ES)', 'ES=F'),
        # Asian market indices
        'NIKKEI': ('NIKKEI', '^N225'),
        'N225': ('NIKKEI', '^N225'),
        '^N225': ('NIKKEI', '^N225'),
        'HSI': ('HSI', '^HSI'),
        '^HSI': ('HSI', '^HSI'),
        'SSE': ('SSE', '000001.SS'),
        '000001.SS': ('SSE', '000001.SS'),
        'KOSPI': ('KOSPI', '^KS11'),
        '^KS11': ('KOSPI', '^KS11'),
        'STI': ('STI', '^STI'),
        '^STI': ('STI', '^STI'),
        'NIFTY': ('NIFTY', '^NSEI'),
        '^NSEI': ('NIFTY', '^NSEI'),
        'TAIEX': ('TAIEX', '^TWII'),
        '^TWII': ('TAIEX', '^TWII'),
        'ASX': ('ASX', '^AXJO'),
        '^AXJO': ('ASX', '^AXJO'),

        'DJI': ('DJI', '^DJI'),
        '^DJI': ('DJI', '^DJI'),
        'DOW': ('DJI', '^DJI'),
        'NDQ': ('NDQ', '^IXIC'),
        'IXIC': ('NDQ', '^IXIC'),
        '^IXIC': ('NDQ', '^IXIC'),
        'NASDAQ': ('NDQ', '^IXIC'),
        'COMP': ('NDQ', '^IXIC'),
        'SPX': ('SPX', '^GSPC'),
        'GSPC': ('SPX', '^GSPC'),
        '^GSPC': ('SPX', '^GSPC'),
        'NDX': ('NDX', '^NDX'),
        '^NDX': ('NDX', '^NDX'),
    }

    _index_cache = {}
    _index_lock = threading.Lock()
    _index_cache_seconds = 300

    def _get_index_message(self, symbol):
        label, ticker = self._index_symbols[symbol.upper()]

        with self._index_lock:
            now = time.monotonic()
            cached = self._index_cache.get(ticker)

            if cached and now < cached[0]:
                return cached[1]

            try:
                data = yf.Ticker(ticker).history(
                    period="5d", timeout=10
                )

                closes = data["Close"].dropna()

                if len(closes) < 2:
                    raise ValueError("Insufficient index data")

                price = float(closes.iloc[-1])
                previous = float(closes.iloc[-2])

                if not all(map(math.isfinite, (price, previous))):
                    raise ValueError("Invalid index data")

                if previous <= 0:
                    raise ValueError("Invalid previous close")

                change = price - previous
                percent = change / previous * 100
                date = closes.index[-1].strftime("%Y-%m-%d")

                arrow = '\u25b2' if change >= 0 else '\u25bc'
                color = 'green' if change >= 0 else 'red'

                movement = (
                    f"{arrow} {change:+,.2f} "
                    f"({percent:+.2f}%)"
                )

                result = (
                    ircutils.bold(label)
                    + f" {price:,.2f} "
                    + ircutils.mircColor(movement, color)
                    + f" [{date}]"
                )

                ttl = self._index_cache_seconds

            except Exception:
                result = f"{label}: Index data temporarily unavailable."
                ttl = 60

            self._index_cache[ticker] = (
                time.monotonic() + ttl, result
            )

            return result


    @wrap([])
    def futures(self, irc, msg, args):
        """Returns E-mini Dow, Nasdaq-100 and S&P 500 futures quotes."""
        messages = [self._get_index_message(symbol) for symbol in ("YM=F", "NQ=F", "ES=F")]
        irc.replies(messages, joiner=" | ")

    @wrap([])
    def market(self, irc, msg, args):
        """Returns Dow Jones, Nasdaq and S&P 500 index data."""

        self._reply_us_indexes(irc)

    @wrap([])
    def markets(self, irc, msg, args):
        """Returns Dow Jones, Nasdaq and S&P 500 index data."""
        self._reply_us_indexes(irc)

    def _reply_us_indexes(self, irc):
        messages = [
            self._get_index_message(symbol)
            for symbol in ('DJI', 'NDQ', 'SPX')
        ]

        irc.replies(messages, joiner=' | ')


    # SystemHalt Yahoo Finance stock support
    _stock_cache = {}
    _stock_lock = threading.Lock()
    _stock_cache_seconds = 300
    _stock_cache_max = 1024

    def _get_yahoo_stock(self, symbol):
        symbol = symbol.upper()

        with self._stock_lock:
            now = time.monotonic()
            cached = self._stock_cache.get(symbol)

            if cached and now < cached[0]:
                return cached[1]

            try:
                data = yf.Ticker(symbol).history(
                    period="5d",
                    auto_adjust=False,
                    timeout=10
                )

                closes = data["Close"].dropna()

                if len(closes) < 2:
                    raise ValueError("Insufficient stock data")

                price = float(closes.iloc[-1])
                previous = float(closes.iloc[-2])

                if not all(map(math.isfinite, (price, previous))):
                    raise ValueError("Invalid stock data")

                if price <= 0 or previous <= 0:
                    raise ValueError("Invalid stock price")

                change = price - previous
                percent = change / previous * 100
                date = closes.index[-1].strftime("%Y-%m-%d")

                arrow = "\u25b2" if change >= 0 else "\u25bc"
                color = "green" if change >= 0 else "red"

                movement = (
                    f"{arrow} {change:+,.2f} "
                    f"({percent:+.2f}%)"
                )

                result = (
                    ircutils.bold(symbol)
                    + f" {price:,.2f} "
                    + ircutils.mircColor(movement, color)
                    + f" [{date}]"
                )

            except Exception:
                result = None

            if len(self._stock_cache) >= self._stock_cache_max:
                self._stock_cache.pop(
                    next(iter(self._stock_cache)), None
                )

            ttl = self._stock_cache_seconds if result else 60

            self._stock_cache[symbol] = (
                time.monotonic() + ttl, result
            )

            return result

    def get_symbol(self, irc, session, symbol):
        api_key = self.registryValue('alphavantage.api.key')
        if not api_key:
            irc.error(f'{symbol}: Yahoo Finance data is unavailable. '
                      'An administrator can configure Alpha Vantage fallback via '
                      'supybot.plugins.Markets.alphavantage.api.key.', Raise=True)

        try:
            response = session.get(
                'https://www.alphavantage.co/query',
                params={'function': 'GLOBAL_QUOTE', 'symbol': symbol, 'apikey': api_key},
                timeout=10,
                allow_redirects=False,
            )
            if response.status_code != 200:
                irc.error(f'{symbol}: Alpha Vantage data is temporarily unavailable.', Raise=True)
            data = response.json()
        except (requests.RequestException, ValueError):
            irc.error(f'{symbol}: Alpha Vantage data is temporarily unavailable.', Raise=True)
        if not isinstance(data, dict):
            irc.error(f'{symbol}: Alpha Vantage returned an invalid response.', Raise=True)
        return data

    def get_message(self, irc, session, symbol):
        # Do regex checking on symbol to ensure it's valid
        if not re.fullmatch(r'[\w^=:.\-]{1,10}', symbol):
            irc.errorInvalid('symbol', symbol, Raise=True)

        if symbol.upper() in self._index_symbols:
            return self._get_index_message(symbol)

        # Try Yahoo Finance first.
        yahoo_result = self._get_yahoo_stock(symbol)

        if yahoo_result is not None:
            return yahoo_result

        # Fall back to Alpha Vantage.
        # Get data from API
        data = self.get_symbol(irc, session, symbol)

        if not data:
            irc.error("{symbol}: An error occurred.".format(symbol=symbol), Raise=True)

        if 'Error Message' in data.keys():
            irc.error(f'{symbol}: Alpha Vantage rejected the symbol.', Raise=True)

        if not data.get('Global Quote', {}).get('01. symbol'):
            irc.error(
                f"{symbol}: Stock data unavailable or API limit reached.",
                Raise=True
            )

        symbol = data['Global Quote']['01. symbol']
        # open = data['Global Quote']['02. open']
        # high = data['Global Quote']['03. high']
        # low = data['Global Quote']['04. low']
        price = float(data['Global Quote']['05. price'])
        # volume = data['Global Quote']['06. volume']
        # latest_trading_day = data['Global Quote']['07. latest trading day']
        # previous_close = data['Global Quote']['08. previous close']
        change = float(data['Global Quote']['09. change'])
        change_percent = float(data['Global Quote']['10. change percent'].strip('%'))

        message = (
            '{symbol} {price:g} '
        )

        if change >= 0.0:
            message += ircutils.mircColor('\u25b2 {change:g} ({change_percent:g}%)', 'green')
        else:
            message += ircutils.mircColor('\u25bc {change:g} ({change_percent:g}%)', 'red')

        message = message.format(
            symbol=ircutils.bold(symbol),
            price=price,
            change=change,
            change_percent=change_percent,
        )

        return message

    @wrap([many('something')])
    def stock(self, irc, msg, args, symbols):
        """<symbol> [<symbol> [<symbol> ...]]

        Returns stock data for single or multiple symbols"""

        max_symbols = self.registryValue('alphavantage.maxsymbols')
        count_symbols = len(symbols)

        if count_symbols > max_symbols:
            irc.error("Too many symbols. Maximum count {}. Your count: {}".format(max_symbols, count_symbols), Raise=True)

        with requests.Session() as session:
            messages = [
                self.get_message(irc, session, symbol)
                for symbol in symbols
            ]

        irc.replies(messages, joiner=' | ')


Class = Markets


# vim:set shiftwidth=4 softtabstop=4 expandtab textwidth=79:
