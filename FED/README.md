# FED — Federal Fiscal Data for Limnoria

Version 1.0.0. Python 3.10+, Limnoria, and outbound HTTPS access. No extra Python packages or API keys.

Retrieves public federal finance statistics from the [U.S. Treasury Fiscal Data API](https://fiscaldata.treasury.gov/api-documentation/). This is **U.S. Treasury data**, not Federal Reserve monetary policy or live Treasury market yields.

## Installation

Copy the FED folder into the bot's configured plugins directory, so that it contains FED/plugin.py and FED/__init__.py. Load as the bot owner.

    !load FED
    !fed status
    !fed debt

Use the bot's configured command prefix instead of ! if different. No credentials are needed. Restart the bot when replacing an existing installation if a reload does not refresh imported helper modules.

## Commands

### National debt (business-day reporting)

| Command | Description |
|---|---|
| !fed / !fed summary | Debt, monthly budget and Treasury cash summary |
| !fed debt [YYYY-MM-DD] | Total debt, public holdings and intragovernmental holdings |
| !fed debt exact [YYYY-MM-DD] | Report all three dollar values to the penny |
| !fed public [YYYY-MM-DD] | Debt held by the public |
| !fed intragov [YYYY-MM-DD] | Intragovernmental holdings |
| !fed change | Change in total debt since the previous reported observation |
| !fed history | Last three reported debt observations |
| !fed debtlimit [YYYY-MM-DD] | Statutory limit, calculated debt subject to limit and arithmetic difference from rounded DTS balances |

### Federal budget (monthly)

| Command | Description |
|---|---|
| !fed budget [YYYY-MM] | Reported federal receipts, outlays and deficit or surplus |
| !fed revenue [YYYY-MM] | Total receipts |
| !fed spending [YYYY-MM] | Total outlays |
| !fed deficit [YYYY-MM] | Reported deficit or surplus |
| !fed ytd [YYYY-MM] | Fiscal year-to-date receipts, outlays and balance |
| !fed revenue top [YYYY-MM] | Top five positive receipt categories using MTS table hierarchy |
| !fed spending top [YYYY-MM] | Top five positive outlay categories using MTS table hierarchy |

### Daily Treasury operations

| Command | Description |
|---|---|
| !fed cash [YYYY-MM-DD] | Treasury General Account closing balance |
| !fed deposits [YYYY-MM-DD] | Total daily TGA deposits |
| !fed withdrawals [YYYY-MM-DD] | Total daily TGA withdrawals |
| !fed refunds [YYYY-MM-DD] | Reported business and individual tax refunds, today, MTD and FYTD |
| !fed taxes [YYYY-MM-DD] | Sum of reported DTS tax-deposit categories (excludes customs), today, MTD and FYTD |

### Treasury securities

| Command | Description |
|---|---|
| !fed rates [YYYY-MM] | Average outstanding Treasury bill, note, bond and marketable security rates (not live yields) |
| !fed interest [YYYY-MM] | Sum of reported public-debt interest expense line items, monthly and FYTD |
| !fed securities [YYYY-MM] | Outstanding bills, notes, bonds, TIPS, FRNs, marketable and nonmarketable totals |
| !fed auctions | Three most recent available completed auctions |
| !fed upcoming | Up to three announced auctions without published results |
| !fed exchange Canada | Latest official Treasury reporting exchange rate, foreign units per USD; not spot FX |

### Help and administration

| Command | Description |
|---|---|
| !fed help | Command syntax |
| !fed status | Fresh API connectivity check and latest debt reporting date |
| !config supybot.plugins.FED.cacheSeconds 900 | Set cache to 15 minutes (default) |

Examples: !fed debt 2024-12-31, !fed budget 2024-12, !fed spending top, !fed rates.

## Data interpretation and behavior

- Amounts are parsed with Python Decimal. T, B, M and K mean trillion, billion, million and thousand U.S. dollars. Daily Treasury Statement and public-debt securities tables provide rounded millions; the client converts them to dollars. The MTS actual receipts and outlays fields are already dollar values.
- All observations show their reporting date. A requested historical date must match exactly, including weekends or holidays when no observation may exist. Treasury reporting dates and release dates are not necessarily the same.
- Fiscal year starts October 1. Fiscal year-to-date amounts are reported values, not a sum of incomplete months. Budget balance uses Treasury's signed total (negative deficit, positive surplus).
- Debt subject to limit is calculated from reported rounded DTS debt categories when there is no standalone total; the arithmetic difference is not a measure of available cash or extraordinary measures.
- Revenue and spending ranks exclude total/subtotal rows and aggregate disjoint children of category headings; negative net offsets are omitted from positive rankings.
- Daily tax deposits use current operating-cash tax categories, not the discontinued legacy Federal Tax Deposits table. Refunds use reported disjoint business/individual categories. Historical availability varies by table schema.
- Interest expense is the sum of the detailed signed interest-expense line items, not the same measure as net interest outlays. The average rates table describes outstanding debt, not a policy interest rate or live bond-market quote.
- Recent auction results use the current updated securities auction endpoint. Upcoming listings are announced auctions without published results; they are not estimates of unannounced future events.
- Cache is in-memory with a bounded number of entries, HTTPS timeouts and one retry for temporary HTTP 502/503/504 failures. Partial reports are rejected instead of treated as complete. Null values are not zero.
- Data comes from Treasury's public datasets, and reporting times vary by dataset. This plugin is informational, not financial advice.

## Sources

- [Fiscal Data API documentation](https://fiscaldata.treasury.gov/api-documentation/)
- [Debt to the Penny](https://fiscaldata.treasury.gov/datasets/debt-to-the-penny/)
- [Daily Treasury Statement](https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/)
- [Monthly Treasury Statement](https://fiscaldata.treasury.gov/datasets/monthly-treasury-statement/)
- [Average Interest Rates](https://fiscaldata.treasury.gov/datasets/average-interest-rates-treasury-securities/)
- [Interest Expense](https://fiscaldata.treasury.gov/datasets/interest-expense-debt-outstanding/)
- [Monthly Statement of Public Debt](https://fiscaldata.treasury.gov/datasets/monthly-statement-public-debt/)
- [Treasury Securities Auctions](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/)
- [Reporting Rates of Exchange](https://fiscaldata.treasury.gov/datasets/treasury-reporting-rates-exchange/)

## Tests

Run from the directory containing FED:

    python3 FED/test_client.py
    python3 FED/test_plugin.py

The tests run offline without Limnoria or a key. The command handler tests use minimal IRC/Limnoria stubs. Live endpoint verification included current debt, cash, budget, reported categories, debt limit, taxes, refunds, rates, interest, securities, auctions, upcoming auctions, exchange rates, historical debt, historical budget and fiscal YTD. Deployment on a live bot remains a separate validation step.
