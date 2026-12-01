# Markets

Stocks, market indexes, and U.S. equity index futures for Limnoria. This is the SystemHalt fork of Valentin Lorentz's Stocks plugin, which was based on [sopel-stocks by Rusty Bower](https://github.com/RustyBower/sopel-stocks/).

## Install

1. Copy the entire `Markets` directory into a directory listed in `supybot.directories.plugins`.
2. Install `requests` and `yfinance` in the same Python environment as Limnoria. In a virtualenv, run `python -m pip install requests yfinance`. With pipx, use `pipx inject limnoria requests yfinance`.
3. As the bot owner, run `!load Markets` using your bot's command prefix.

## Commands

| Command | What it shows |
| --- | --- |
| `!stock AAPL MSFT` | Quote and change from the previous close for one or more symbols. |
| `!stock NIKKEI HSI` | Look up individual indexes using built-in aliases. Other aliases include SSE, KOSPI, STI, NIFTY, TAIEX, and ASX. |
| `!market` or `!markets` | Dow Jones Industrial Average, Nasdaq Composite, and S&P 500. |
| `!futures` | E-mini Dow (YM), Nasdaq-100 (NQ), and S&P 500 (ES) futures. |

If you run another plugin that also provides `stock`, use a qualified command such as `!markets stock AAPL`.

## Providers and settings

Yahoo Finance is the primary provider through [yfinance](https://ranaroussi.github.io/yfinance/index.html). The plugin compares the last two available daily price observations and shows the latest observation date. Successful Yahoo results are cached for five minutes. Check Yahoo's terms before using the data in a public or commercial deployment.

Alpha Vantage is an optional fallback for individual symbols when Yahoo data is unavailable. It requires your own [Alpha Vantage API key](https://www.alphavantage.co/support/#api-key). Configure it privately as the bot owner.

```text
!config supybot.plugins.Markets.alphavantage.api.key YOUR_KEY
```

The existing `supybot.plugins.Markets.alphavantage.maxsymbols` setting limits a single `stock` request to 10 symbols by default, regardless of provider.

## License

[MIT](LICENSE). Upstream copyright notices are preserved.
