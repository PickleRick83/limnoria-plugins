# Limnoria Plugins

Thirty-seven independently installable plugins for Limnoria IRC bots.

| Plugin | Command | What it does |
| --- | --- | --- |
| [APIStatus](APIStatus/) | `!apistatus` | Check public API status and latency with APIzone and browse 50 featured services. |
| [AutoOper](AutoOper/) | Automatic OPER login | Authenticate as an IRC operator after SASL on one configured TLS network, with a private local credential file. |
| [BatchedRSS](BatchedRSS/) | `!batchedrss` | Fetch RSS and Atom feeds and announce headlines in paced batches on configured IRC networks. |
| [Bible](Bible/) | `!bible` | Offline KJV, WEB and ASV scripture lookup, comparison, search, biblical history, people, places, and opt-in daily verses. |
| [CinemaDB](CinemaDB/) | `!movie`, `!tv`, `!cinema` | Live movie and television metadata, IMDb ratings and title links, cast, awards, box office, seasons and episodes via OMDb; no local result storage. |
| [Cocktail](Cocktail/) | `!cocktail` | Find a recipe by name or get a random recipe from TheCocktailDB. |
| [CTCPQuery](CTCPQuery/) | `!version`, `!ping` | Query another IRC user's CTCP VERSION response or measure CTCP PING round-trip time. |
| [CyberWatch](CyberWatch/) | `!cyber` | Defensive vulnerability intelligence: CVE severity, CISA KEV, FIRST EPSS, Debian security and opt-in single-origin advisory alerts. |
| [DomainWhois](DomainWhois/) | `!dwhois` | Look up public domain registration records using IANA's RDAP directory and registry services. |
| [DuckMarsh](DuckMarsh/) | `!duck`, `!bang`, `!photo`, `!rescue`, `!shop` | Original multiplayer arcade wildlife game with automatic random encounters, virtual XP and coins, equipment, weather, daily challenges, persistent rankings and shared relay support. |
| [Econ](Econ/) | `!econ` | Look up the latest or historical U.S. GDP, inflation, and jobs figures from FRED. |
| [EIA](EIA/) | `!eia`, `!petro`, `!electric`, `!grid` | U.S. petroleum and electricity statistics, weekly crude data, international JODI oil statistics, and optional live grid operator data. |
| [Evil](Evil/) | `!evil` | Post a random English roast from Evil Insult Generator, with built-in fallback lines. |
| [Exchange](Exchange/) | `!fx` | Convert currencies using ECB reference rates and list supported currency codes. |
| [FED](FED/) | `!fed` | U.S. Treasury fiscal data: national debt, federal budget, daily cash operations, interest expense, securities and auctions. |
| [FluxWeather](FluxWeather/) | `!w`, `!fc`, `!hfc`, `!aq`, `!sun`, `!alerts` | Weather, forecasts, air quality, daylight, and U.S. NOAA/NWS alerts. |
| [Geomag](Geomag/) | `!geomag` | Latest total magnetic field strength in nT and observation time in UTC for Boulder (BOU), Belsk (BEL), and Canberra (CNB), via the British Geological Survey's INTERMAGNET data service. |
| [HamRadio](HamRadio/) | `!ham` | Amateur radio tools: solar and HF conditions, DX/POTA/SOTA spots, digital reception reports, satellite orbits and optional pass predictions, callsigns, and antenna/grid calculators. |
| [HistoryNow](HistoryNow/) | `!history` | Offline historical events for today or a chosen calendar date, with two events per day and linked source attribution. |
| [Lotto](Lotto/) | `!lotto` | Show the latest published Mega Millions and Powerball draws from NY Open Data. |
| [Markets](Markets/) | `!stock`, `!market`, `!markets`, `!futures` | Stock quotes, indexes, and U.S. equity index futures. |
| [NetPrivacy](NetPrivacy/) | `!netpriv` | Public IPv4/IPv6 metadata, domain resolution and DNS records, optional private NOTICE delivery and a private email self-check link. |
| [NetworkEnforcer](NetworkEnforcer/) | `!enforcer` | Supervised IRC network moderation, flood/spam alerts, whitelist/blacklist, staff roles, policy controls and SQLite audit history. |
| [OfflineTell](OfflineTell/) | `!tell`, `!tellhere`, `!untell` | Queue a private notice or a channel message for the next time a nickname joins or speaks. |
| [OilAndMiles](OilAndMiles/) | `!car` | Look up trouble codes, coolant specs, prices for individual repair jobs, warranty programs, owner complaints, and U.S. recalls. |
| [OpenRouterAI](OpenRouterAI/) | `!ai` | Conversational AI via OpenRouter with free-model selection, conversation memory, configurable reply length and optional nickname-addressed chat. |
| [PhoneLookup](PhoneLookup/) | `!phone` | Show offline numbering-plan metadata by IRC notice, with optional live providers. |
| [Quake](Quake/) | `!quake` | Show the three latest worldwide earthquakes of magnitude 1.0 or higher from USGS, with magnitude, location, and UTC time. |
| [QuizArena](QuizArena/) | `!quiz` | Offline multiplayer trivia with 10,000 questions, 25 categories, two progressive hints, direct chat answers, team and solo modes, persistent rankings, and optional shared relay games. |
| [RelayGuard](RelayGuard/) | `!relayguard` | Universal incoming relay-copy suppression for selected linked channels, with owner-only status and counters. |
| [SantaRoast](SantaRoast/) | `!santaroast` | Offline playful Christmas and technical roasts with 1,200 combinations, festive IRC colors, cooldowns, opt-outs and persistent statistics. |
| [SantaTracker](SantaTracker/) | `!santaroast tech Nick` | Give a present channel member a playful technical Christmas roast. See [SantaRoast](SantaRoast/) for categories, opt-outs and statistics. |
| `!santa` | Offline fictional Christmas Eve Santa tracker with 73 locations, festive IRC colors, non-repeating updates and a 5 AM EST homecoming. |
| [Tz](Tz/) | `!tz` | Look up a city's local time or convert between cities and IANA time zones. City lookups use Open-Meteo geocoding. |
| [UnitConvert](UnitConvert/) | `!convert` | Convert temperature, distance, weight, storage sizes, and transfer rates offline. |
| [URLGuard](URLGuard/) | Automatic link previews | Show page titles and optional Quad9 domain-check tags for links posted in IRC. |
| [Volcano](Volcano/) | `!volcano` | Weekly global activity, continuing eruptions, and volcano lookups using Smithsonian and USGS data. |
| [WhoAlerts](WhoAlerts/) | `!whoalerts` | The three latest WHO Disease Outbreak News bulletins, with an option to open a specific item. |

## Requirements

- A working [Limnoria bot](https://docs.limnoria.net/use/install.html) and a bot owner account.
- Python 3.10 or newer, or the higher minimum required by your Limnoria version.
- Outbound HTTPS for live data lookups. Bible, DuckMarsh, HistoryNow, OfflineTell, QuizArena, SantaRoast, SantaTracker, UnitConvert and PhoneLookup's basic lookup run offline. See the provider setup below for API keys.
- Tz and SantaTracker need an IANA time-zone database. Install your OS's `tzdata` package or install the Python `tzdata` package in the same environment as Limnoria if your OS does not supply the database.

## Install

Download the source from **Code → Download ZIP** on GitHub and extract it. Copy the plugin folders you want into your bot's configured plugin directory. If you are unsure which directory to use, check `supybot.directories.plugins` in the bot's configuration or ask the bot owner to run `!config supybot.directories.plugins` privately.

Each folder must remain directly inside a plugin directory. For example, Limnoria should see `plugins/Geomag/plugin.py` and `plugins/Geomag/__init__.py`.

For Bible, run `python3 plugins/Bible/prepare_data.py` from the bot's working directory before loading it. This expands and verifies the bundled offline scripture database without any network request.

Sign in as the bot owner and load the plugins you copied. These examples use `!` as the command prefix. Use the prefix configured on your bot.

```text
!load APIStatus
!load AutoOper
!load BatchedRSS
!load Bible
!load CinemaDB
!load Cocktail
!load CTCPQuery
!load CyberWatch
!load DomainWhois
!load DuckMarsh
!load Econ
!load EIA
!load FED
!load Evil
!load FluxWeather
!load Exchange
!load Lotto
!load Markets
!load NetPrivacy
!load NetworkEnforcer
!load OfflineTell
!load OilAndMiles
!load OpenRouterAI
!load PhoneLookup
!load Geomag
!load HamRadio
!load HistoryNow
!load Quake
!load QuizArena
!load RelayGuard
!load SantaRoast
!load SantaTracker
!load Tz
!load UnitConvert
!load URLGuard
!load Volcano
!load WhoAlerts
```

## Examples

| Command | Result |
| --- | --- |
| `!tell Alex The build is ready` | Deliver a NOTICE on the same network. The request is public in a channel. See [OfflineTell](OfflineTell/) for private submission and command conflicts. |
| `!apistatus github` | Check GitHub’s API status and response time. |
| `!apistatus list` | Browse 50 featured services. Use `!more` for page two. |
| `!batchedrss health` | Show feed health. See the [BatchedRSS guide](BatchedRSS/) for setup and subscription commands. |
| `!bible John 3:16` | Read scripture in the configured translation. |
| `!bible compare John 3:16` | Compare KJV, WEB and ASV. |
| `!bible concordance faith --nt` | Find whole-word matches in the New Testament. |
| `!bible person Moses` | Explore biblical figures and reading references. |
| `!bible history` | Browse the biblical history timeline. |
| `!bible daily` | Read the verse of the UTC day. |
| `!geomag` | Latest readings from the three observatories. |
| `!ham` | Solar flux, Kp and current space-weather scales. |
| `!ham dx 20m CW` | Browse recent DX spots filtered by band and mode. |
| `!ham pota` | Browse recent park activations. |
| `!ham antenna 14.2` | Estimate half-wave dipole and quarter-wave element lengths. |
| `!ham passes FN31 ISS` | Predict satellite passes (optional Skyfield dependency). |
| `!quake` | Latest qualifying USGS earthquakes. |
| `!quiz start` | Start a multiplayer trivia game and answer directly in chat without a command prefix. |
| `!quiz start science 10` | Play ten questions in the Science category. |
| `!quiz hint` | Reveal the next available hint. |
| `!quiz leaderboard` | Show persistent player rankings. |
| `!quiz bank` | Show the size of the offline question bank. |
| `!santa` | Track Santa's imaginary Christmas preparations, worldwide journey, or return to the North Pole. |
| `!relayguard status` | Privately show relay duplicate-filter settings and aggregate counters (owner only). |
| `!tz Knoxville, US` | Current local time in Knoxville. Add a region or country for ambiguous city names. |
| `!tz Ballarat -> Knoxville` | Current local time in both cities. |
| `!tz 8pm New York -> London` | Convert 8 PM on the current date in New York. |
| `!tz 2026-12-01 20:00 America/New_York -> Europe/London` | Convert using the offsets in effect on the specified date. |
| `!convert 72 F to C` | Convert Fahrenheit to Celsius. |
| `!convert 1 GiB to MB` | Convert gibibytes to megabytes. |
| `!convert 100 Mbps to MB/s` | Convert megabits per second to megabytes per second. Lowercase `b` means bits, uppercase `B` means bytes. |
| `!convert units` | List supported units. |
| `!volcano` | Weekly global activity, with continuing eruptions as a fallback. |
| `!volcano active` | Continuing eruptions from the Smithsonian catalog. |
| `!volcano us` | Recent USGS observatory notices. |
| `!volcano Mount Fuji` | Look up a volcano by name. A six-digit Smithsonian volcano number also works. |
| `!whoalerts` | Show the three latest WHO bulletins. |
| `!whoalerts 1` | Show the first bulletin and its direct link. Choose an item from 1 to 3. |
| `!movie Interstellar` | Live movie details, ratings, credits and plot. |
| `!movie search Batman --page 2` | Search movies by title, with IMDb identifiers. |
| `!tv Breaking Bad` | Series information and available season count. |
| `!tv season Breaking Bad 1` | Browse available episodes. |
| `!tv episode Breaking Bad 1 1` | Look up an individual episode. |
| `!cinema status` | Check OMDb API access. |
| `!cocktail margarita` | Show a recipe or a list of matching names. |
| `!cocktail random` | Show a random recipe. |
| `!version Nick` | Request the target user's CTCP client version. |
| `!ping Nick` | Measure the target user's CTCP PING round-trip time. |
| `!cyber cve CVE-2021-44228` | View CVE details, severity, KEV and EPSS information. |
| `!cyber kev` | Browse recent known exploited vulnerabilities. |
| `!cyber debian trixie openssl` | Review Debian package security status. |
| `!cyber alerts status` | Privately check opt-in alert settings (owner only). |
| `/msg YourBot cyber alerts on #example` | Enable alerts via an owner-only private message on the destination network. |
| `!duck start` | An origin channel operator or bot owner enables random wildlife encounters. |
| `!bang` | Attempt to catch a duck during an active encounter. |
| `!photo` / `!rescue` | Interact with special wildlife encounters. |
| `!shop guns` | List all available virtual accessories (no pagination). |
| `!duck top` | Show persistent XP rankings. |
| `!dwhois example.com` | Look up available public RDAP details. |
| `!econ` | Show the latest real GDP, CPI, unemployment, and payroll figures. |
| `!econ gdp 2024-Q2` | Show real GDP and annualized quarterly growth for the specified quarter. |
| `!econ inflation 2024-06` | Show CPI and its year-over-year change for the specified month. |
| `!econ jobs 2024-06` | Show unemployment, nonfarm payrolls, and the monthly payroll change where available. |
| `!petro weekly` | Latest available weekly U.S. crude production, trade and inventories. |
| `!petro world Canada` | Monthly crude oil statistics from JODI. |
| `!electric price TX residential` | Latest available residential retail electricity price in Texas. |
| `!grid ercot` | Live regional grid demand and fuel mix (optional dependency). |
| `!fed debt exact` | Latest national debt to the penny. |
| `!fed budget` | Monthly federal receipts, outlays and deficit or surplus. |
| `!fed cash` | Latest Treasury General Account closing balance. |
| `!fed auctions` | Latest available completed Treasury securities auctions. |
| `!fed debt 2024-12-31` | Exact historical reporting-date lookup. |
| `!evil` | Post a random English roast. |
| `!fx` | Show common rates for 1 USD. |
| `!fx USD CAD` | Show the USD-to-CAD rate. |
| `!fx 100 USD CAD` | Convert 100 USD to CAD. |
| `!fx currencies` | List ECB currency codes. |
| `!lotto` | Show the latest published draw for both games. |
| `!lotto powerball` | Show the latest Powerball draw. Use `!lotto mega millions` for Mega Millions. |
| `!netpriv status` | Check availability of the HackMyIP API. |
| `!netpriv ip 8.8.8.8` | Public DNS resolver metadata and approximate location. |
| `!netpriv ip 8.8.8.8 --notice` | Deliver IP results by private IRC NOTICE. |
| `!netpriv domain example.com` | Resolve public IPv4 and IPv6 DNS records. |
| `!netpriv dns example.com MX` | Look up a specified DNS record type (A, AAAA, MX, NS, TXT, CNAME, CAA or SOA). |
| `!netpriv dns example.com TXT --notice` | Deliver DNS results by private IRC NOTICE. |
| `!netpriv email` | Receive the private email self-check link by NOTICE. |
| `!car code P0420` | Explain an OBD-II code and what the code alone can establish. |
| `!car coolant 2017 Honda CR-V` | Look up the coolant specified in the owner’s manual. |
| `!car jobs` | List published repair jobs. Use `!car jobs brake` to filter the list. |
| `!car cost timing-belt 2019 Acura TLX` | Estimate one job for a listed vehicle. This example returns independent shop and dealer ranges for timing belt replacement, including parts and labor. |
| `!car recalls 2017 Honda CR-V` | List U.S. recall campaigns for the model year from NHTSA. |
| `!ai Explain BGP` | Ask a question with conversation memory. |
| `!ai models` | Browse free text models. |
| `!ai length detailed` | Set detailed responses for the current conversation. |
| `!ai reset` | Clear the current conversation. |
| `!phone GB 020 7946 0958` | Look up offline numbering-plan data and reply by notice. |
| `!phone live +1 202-555-0142` | Request NumLookup data in an enabled channel or by private message as the bot owner. |

See the [FluxWeather guide](FluxWeather/) for weather setup and the [Markets guide](Markets/) for stock, index, and futures examples and provider configuration.

## Optional provider setup

Run the configuration commands as the bot owner in a private message. Use absolute paths to key files that only the bot service account can read. Store one API key per file.

FED uses the public U.S. Treasury Fiscal Data API and needs no key or additional Python dependencies. See the [FED guide](FED/) for supported commands, reporting periods and units.

Econ uses the public FRED CSV feed and needs no API key. It saves the last successful download in Limnoria’s data directory for use when the feed is temporarily unavailable.

### Bible

No API key or external service is needed. The bundled scripture database contains KJV, archived WEB and ASV texts. Run `python3 plugins/Bible/prepare_data.py` once to expand and verify the local database from the included archive. Daily announcements are disabled by default and owner-controlled; choose one origin per linked channel. See the [Bible guide](Bible/) for commands, data provenance, edition notes and configuration.

### CinemaDB

Register for an [OMDb API key](https://www.omdbapi.com/apikey.aspx) and store it in the bot's configured data directory as `cinema-omdb.key`, readable only by the bot service account (`chmod 600`). The plugin queries OMDb over HTTPS, never caches or stores movie records, and provides IMDb ratings and links when available. See the [CinemaDB guide](CinemaDB/) for all commands, private notices, flood protection, relay settings and provider attribution.

### Cocktail

The built-in TheCocktailDB key `1` is for development or educational use. For other deployments, follow [TheCocktailDB's API guidance](https://www.thecocktaildb.com/api.php) and configure your own key if needed.

```text
!config supybot.plugins.Cocktail.keyFile /path/to/cocktaildb.key
```

### CyberWatch

No API key is required for basic lookups. An optional NVD key can be saved in a mode-600 file in the bot data directory and configured via `supybot.plugins.CyberWatch.nvdKeyFile`. Scheduled security announcements are disabled by default; enable them on one origin network per linked channel. Owners can administer a specified channel via private messages starting with v1.0.1. See the [CyberWatch guide](CyberWatch/) for commands, rate limits and persistent alert settings.

### DuckMarsh

No API key or extra dependencies. Automatic encounters are disabled until an operator or owner starts the game. On flood-sensitive networks use Limnoria's bot-wide queue throttle, for example `!config supybot.protocols.irc.throttleTime 2.0`. See the [DuckMarsh guide](DuckMarsh/) for gameplay, complete shop catalog, channel-scoped `!reload`, timers, relay settings and upgrade instructions.

### EIA

Register for an [EIA Open Data API key](https://www.eia.gov/opendata/). Store it in the bot's configured data directory as `eia-api.key`, readable only by the bot service account, or supply `EIA_API_KEY` in the service environment. JODI's public CSV data does not require a key. Optional grid commands use `gridstatus`; see the [EIA guide](EIA/) for installation in an isolated environment, command syntax, and provider limitations, including PJM redistribution restrictions.

### HamRadio

No API key required. For optional ISS position and satellite pass predictions, install `skyfield` in the same Python environment as Limnoria (`python -m pip install skyfield`, or `pipx inject limnoria skyfield` for a pipx installation). Other commands need only the standard library. See the [HamRadio guide](HamRadio/) for command syntax, provider limits and relay configuration.

### HistoryNow

No API key or additional dependencies. The bundled calendar contains 732 events across all 366 calendar dates. See the [HistoryNow guide](HistoryNow/) for date lookup syntax, dataset refresh instructions, and CC BY-SA 4.0 attribution.

### NetPrivacy

NetPrivacy uses the keyless HackMyIP API for noncommercial IP metadata and public DNS records. Before loading, configure `netprivacy-protected.txt` in the bot's data directory with all public server addresses, one per line. See the [NetPrivacy guide](NetPrivacy/) for the setup, approximate geolocation limits, relay settings and private email self-check command.

### OpenRouterAI

Create an [OpenRouter API key](https://openrouter.ai/settings/keys) and save it as `openrouter-api.key` in the bot's configured data directory with permissions `600`. No API keys are included. The default model is `openrouter/free`; free-model usage is subject to provider availability and limits. Nickname-addressed chat and relay filtering are optional and disabled by default. See the [OpenRouterAI guide](OpenRouterAI/) for configuration and the complete command list.

### PhoneLookup

Install `phonenumbers` in the same Python environment as Limnoria before loading PhoneLookup. For a virtualenv, run `python -m pip install phonenumbers` with that environment active. For pipx, use `pipx inject limnoria phonenumbers`.

Offline lookups need no key. They report numbering-plan information such as region, line type, and original carrier when available. Use an international dialing code or a two-letter region such as `GB` for local numbers outside the U.S.

NumLookup accepts U.S. and international numbers. It is disabled for channel users by default. Configure a key and enable it per channel if desired. Bot owners can also use it in a private message.

```text
!config supybot.plugins.PhoneLookup.numLookupKeyFile /path/to/numlookup.key
!config channel #example supybot.plugins.PhoneLookup.publicLive True
```

VeriRoute's U.S. current-carrier lookup is available to bot owners by private message. Configure a key to enable it.

```text
!config supybot.plugins.PhoneLookup.keyFile /path/to/veriroute.key
/msg YourBot phone carrier +1 202-555-0142
```

Live modes send the requested number to the chosen provider. Results come back by IRC notice. Use private messages for sensitive lookups because a number typed into a channel is visible there.

### QuizArena

No API key or additional dependencies. The bundled 10,000-question bank works offline; daily challenges are opt-in. Before playing on flood-sensitive networks, configure Limnoria's normal message queue with `!config supybot.protocols.irc.throttleTime 2.0` (a bot-wide setting). See the [QuizArena guide](QuizArena/) for game modes, relay settings, timing and the [question data attribution](QuizArena/QUESTION-SOURCES.md).

### RelayGuard

No API key or additional dependencies. Filtering is disabled with blank relay settings by default. Configure the internal network names, relay nickname, mirrored nickname suffix and linked channel list before enabling. The filter suppresses relayed channel messages before normal plugin callbacks; see the [RelayGuard guide](RelayGuard/) for setup, scope and logging considerations.

### AutoOper and NetworkEnforcer

These administrative plugins are disabled until configured for an explicitly selected network. Use verified TLS, SASL and a private mode-600 credential file; do not put credentials into IRC commands or Git. Network enforcement starts in monitor mode. Read the [AutoOper guide](AutoOper/) and [NetworkEnforcer guide](NetworkEnforcer/) before activating either plugin. The consolidated 1.0.0 public build has offline tests but requires live acceptance testing on your IRCd and services.

## Troubleshooting

- **Plugin not found** — Check the configured directory, the folder name's capitalization, and whether the plugin files are one level below that directory.
- **Command is ambiguous** — Qualify it with the plugin name, for example `!unitconvert convert 72 F to C`.
- **Live data unavailable** — Check the bot log and outbound HTTPS access. External providers can also be temporarily unavailable.
- **Upgrading** — Replace the old plugin folder with the updated copy, then use `!reload <PluginName>` as the bot owner. For plugins with imported helper modules such as EIA, a full bot restart may be needed.

When reporting a problem, include the plugin name, the command you tried, your Python and Limnoria versions, and any relevant log lines with private data removed.

## License

Most plugins use the [MIT license](LICENSE). [BatchedRSS](BatchedRSS/LICENSE) and [FluxWeather](FluxWeather/LICENSE) retain their upstream BSD 3-Clause licenses. [URLGuard](URLGuard/#attribution) includes upstream code by Barry Suridge redistributed with permission. Data providers publish their own terms for their services and data. QuizArena's adapted OpenTriviaQA question data is licensed separately under CC BY-SA 4.0; see [question sources](QuizArena/QUESTION-SOURCES.md). HistoryNow's Wikipedia-derived historical event data is also licensed separately under CC BY-SA 4.0; see [data attribution](HistoryNow/DATA-LICENSE.md).
