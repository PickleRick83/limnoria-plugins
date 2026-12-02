# EIA — Limnoria energy data plugin

Version 1.1.1 • Python 3.10+ • Requires Limnoria and an EIA Open Data API key. Core EIA and JODI commands need no extra Python packages; live grid commands use the optional Grid Status library.

Queries the U.S. Energy Information Administration's API v2 using HTTPS. The petroleum commands use EIA's documented API v2 series-ID compatibility route. Electricity uses API v2 series-ID lookups for retail and generation, plus native annual state profile/capability routes. Data periods and EIA units are included; no HTML scraping or fabricated values.

## Installation

Download or clone the [Limnoria plugins repository](https://github.com/PickleRick83/limnoria-plugins) and copy the `EIA` directory into the bot's configured plugins directory. The resulting path should contain `EIA/plugin.py` and `EIA/__init__.py`.

On a bot configured with the conventional prefix `!`, load via an authorized owner:

    !load EIA

Register at [EIA Open Data](https://www.eia.gov/opendata/). Provide the key using the environment variable `EIA_API_KEY` or a file named `eia-api.key` in the bot's configured data directory. Never paste a key into IRC. The file is read when a command runs and should be readable only by the bot service account.

Example for a bot whose configured data directory is `data/` (run as the bot service account; adjust paths for your installation):

    cd /path/to/bot
    python3 -c 'import os,getpass; from pathlib import Path; os.umask(0o077); p=Path("data/eia-api.key"); p.parent.mkdir(parents=True,exist_ok=True); k=getpass.getpass("EIA API key: ").strip(); assert k, "API key cannot be empty"; p.write_text(k+"\n"); p.chmod(0o600)'

The bot must have outbound HTTPS access to api.eia.gov. Test connectivity:

    !eia status
    !petro production
    !electric price TX residential

## Commands

### Petroleum — U.S. national data

Most metrics are monthly totals. Use an optional YYYY-MM period; reserves use YYYY.

| Command | Description |
|---|---|
| !petro | Latest summary |
| !petro summary 2025-09 | Supply, disposition, stocks and SPR for a selected month |
| !petro production | Field production of crude oil |
| !petro rate | Average crude production rate in barrels per day (EIA units shown) |
| !petro reserves | Annual proved reserves; explicitly labeled crude-only historical fallback when combined series is unavailable |
| !petro consumption | Total product supplied; a proxy for petroleum consumption, not direct measured retail sales |
| !petro sales | Historical prime supplier gasoline sales volumes, not live sales |
| !petro imports | Crude oil imports |
| !petro exports | Crude oil exports |
| !petro trade | Imports and exports |
| !petro refinery | Crude oil net inputs to refineries/blenders |
| !petro stocks | Commercial crude stocks excluding SPR |
| !petro spr | U.S. Strategic Petroleum Reserve inventory |
| !petro gasoline | Finished motor gasoline product supplied |
| !petro history production | Three latest available reported observations for a metric |
| !petro help | List metrics |

### Weekly petroleum — EIA

All rates are weekly estimates in thousand barrels/day; stock levels are end-of-week thousand barrels. Every metric carries its reporting week separately, because publication times can differ.

| Command | Description |
|---|---|
| !petro weekly | All five weekly metrics |
| !petro weekly production | Weekly U.S. crude production rate |
| !petro weekly imports | Weekly crude imports rate |
| !petro weekly exports | Weekly crude exports rate |
| !petro weekly stocks | Commercial crude inventory excluding SPR |
| !petro weekly spr | SPR inventory |
| !petro weekly help | Weekly metrics |

Source: EIA Weekly Petroleum Status Report, https://www.eia.gov/petroleum/supply/weekly/

### International crude oil — JODI

| Command | Description |
|---|---|
| !petro world Canada | Latest available Canadian crude oil observations |
| !petro world SA | Latest Saudi Arabian crude oil observations |
| !petro world US 2026-09 | U.S. crude oil for a requested month |
| !petro world help | Country-code and date syntax |

Sources: Joint Organisations Data Initiative (JODI), JODI-Oil World Database, https://www.jodidata.org/oil/database/data-downloads.aspx. Uses official public CSV downloads, no account or additional API key. Latest country reporting month can differ; missing values are labeled not reported. Crude refinery intake is not retail consumption. Annual files are cached in memory for six hours with a bounded three-year cache; only the required crude oil fields are retained.

### Electricity

Use a two-letter state code or US. Retail sectors: all, residential, commercial, industrial, transportation. Monthly periods use YYYY-MM; state profiles use YYYY.

| Command | Description |
|---|---|
| !electric | Latest national monthly retail summary |
| !electric summary TX | State retail summary |
| !electric retail TX residential | Sales, average price, revenue and customer count |
| !electric sales CA | Retail electricity sales |
| !electric price NY residential | Average retail price (cents/kWh) |
| !electric revenue FL commercial | Retail sales revenue |
| !electric customers OH | Customer count |
| !electric capacity TX | Annual net summer generating capability from state profiles |
| !electric generation TX | Monthly net generation, all fuels/sectors |
| !electric state TX | Annual state electricity profile |
| !electric state TX 2024 | Specific annual state profile |
| !electric price TX residential 2025-09 | Specific monthly retail observation |
| !electric help | List metrics |

### Live electricity grid — optional

Install the optional Python library in a separate virtual environment in the bot's data directory, to avoid changing the Limnoria runtime:

```bash
cd /path/to/bot
python3 -m venv data/eia-grid-venv
data/eia-grid-venv/bin/python -m pip install 'gridstatus==0.37.0'
```

On Debian, if the venv module is missing, install `python3-venv` via apt. If no separate venv exists the bot attempts its own Python interpreter. Restart the bot after upgrading an existing installation so imported helper modules are refreshed. Grid commands fail gracefully when the library is unavailable. The grid worker has a 45-second timeout, a two-request concurrency cap, and two-minute cached responses. It reads only public grid operator datasets; some operators require additional credentials and some metrics are unavailable on individual grids.

| Command | Description |
|---|---|
| !grid ercot | Latest Texas grid demand and fuel mix |
| !grid demand ercot | Latest actual demand (MW) |
| !grid fuelmix ercot | Reported fuel categories (MW) |
| !grid demand caiso | Latest California ISO demand |
| !grid demand nyiso | Latest New York ISO demand |
| !grid forecast caiso | Next forecast interval and peak among available forward 24-hour forecast intervals |
| !grid price pjm | PJM Western Hub unverified hourly wholesale LMP ($/MWh) |
| !grid regions | List supported grid operators |
| !grid help | Show command syntax |

Supported regions: ERCOT, CAISO, PJM, MISO, NYISO, ISO-NE, SPP. Operator zones do not necessarily match state lines. Wholesale LMP is not retail electricity price. Source: grid operator public data via the open-source Grid Status Python package, https://github.com/gridstatus/gridstatus. PJM requires its own registered API key: supply `PJM_API_KEY` to the bot service or store the key in `data/pjm-api.key` (mode 600). Do not paste credentials into IRC. No hosted Grid Status API key is needed for these commands. Availability varies by operator. The PJM free non-member API is intended for internal use; redistribution through public IRC or relays requires appropriate permission under [PJM Data Miner terms](https://www.pjm.com/markets-and-operations/etools/data-miner-2). Leave PJM unconfigured unless the intended use complies with those terms. Other data-provider terms and attribution requirements also apply.

### Administration

- `!eia status` checks API connectivity and authentication.
- `!eia help` displays top-level help.
- `!config supybot.plugins.EIA.cacheSeconds 900` changes the cache lifetime (default 15 minutes); use 0 to disable.
- Standard Limnoria access capabilities apply to commands.

EIA petroleum and state electricity observations and JODI statistics reflect their respective reporting schedules. Grid data is near-real-time where published by the operator. Latest available periods may differ across series. Missing observations are not converted to zero. The live EIA API catalog confirmed the domestic crude + lease condensate proved-reserves route ends in 2021. The prime supplier gasoline sales series is historical as well; the reserve response links to the newer EIA report if applicable. State-level annual data and monthly retail data use different reporting schedules.

## Test

Run tests from the repository or plugins directory: 

```bash
python3 EIA/test_client.py
python3 EIA/test_extra.py
```

The 19 offline tests require neither an EIA key nor Limnoria or Grid Status. Live EIA access requires a registered EIA key.

## Sources

- https://www.eia.gov/opendata/
- https://www.eia.gov/opendata/documentation.php
- https://www.eia.gov/opendata/browser/electricity/state-electricity-profiles/summary
- https://www.eia.gov/naturalgas/crudeoilreserves/

## Limitations and behavior

- Petroleum and electricity datasets may have different reporting periods or incomplete coverage. Historical gasoline sales and proved-reserves series have limited coverage; the latter can fall back to the distinct crude-only series.
- Where an exact date filter fails, the client attempts to select the exact observation from an available unfiltered series; it never substitutes another period.
- Annual capacity and complete annual state profiles may be unavailable due to API errors. State queries can return a clearly labeled monthly fallback (no explicit year) or annual retail price only (explicit year).
- JODI statistics can omit fields; missing values are displayed as not reported.
- Grid demand, fuel mix and forecast metrics depend on each operator's available source data. SPP demand uses its latest published report rather than fetching all reports for the day.
- Temporary gateway errors use bounded alternate request attempts; authentication and rate-limit errors are not retried.

## License

The plugin is covered by the repository's [MIT license](../LICENSE). Provider data and optional dependencies are subject to their own respective licenses and terms.
