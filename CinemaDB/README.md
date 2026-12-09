# CinemaDB 1.0.0

A Limnoria plugin for live movie and television information using the [OMDb API](https://www.omdbapi.com/). It links to IMDb titles and displays IMDb ratings provided by OMDb where available. OMDb is an independent service and is not affiliated with IMDb.

CinemaDB performs live HTTPS lookups. It does not keep a movie database, cache responses, store watchlists, or persist search results. If the API is down, it reports the error rather than returning old data. Python's standard library and Limnoria are the only dependencies.

## Install

Copy the `CinemaDB` directory directly into a configured Limnoria plugin directory. If using the release ZIP, extract it from the bot's working directory (the archive contains `plugins/CinemaDB/`).

Obtain an API key from [OMDb](https://www.omdbapi.com/apikey.aspx) and activate it through the provider's email. The free plan advertises 1,000 requests per day. Using the bot service account, create `data/cinema-omdb.key` (in the configured Limnoria data directory) with one line containing your key. Restrict the file to mode 600:

```bash
chmod 600 data/cinema-omdb.key
```

Never post the key in IRC or commit it to a repository. If the bot uses a different data directory, create the key there or configure an absolute key-file path privately:

```irc
/msg YourBot config supybot.plugins.CinemaDB.keyFile /path/to/omdb.key
/msg YourBot load CinemaDB
/msg YourBot cinema status
```

## Commands

The examples assume the command prefix is `!`. Movie and TV lookups support exact IMDb title IDs directly, an optional release year at the end of the title, or `--year YYYY` to disambiguate. If an automatic year interpretation is not found, the full literal title is tried as a second live lookup (use explicit `--year` to avoid ambiguity). Use `summary` before a title that begins with a reserved subcommand (for example `!movie summary Help`). Double quotes are optional; apostrophes in titles are supported.

| Command | Description |
| --- | --- |
| `!movie Interstellar` | Movie summary, runtime, available credits, ratings, plot, IMDb link. |
| `!movie Dune 2021` | Movie with release year. |
| `!movie search Batman --page 2` | Up to ten search results per API page, including IMDb IDs. |
| `!movie cast Titanic` | Director, available actors, writers. |
| `!movie plot Inception` | Plot; requests fuller plot and shows a concise excerpt. |
| `!movie ratings Gladiator` | IMDb, Rotten Tomatoes and Metacritic ratings where available. |
| `!movie awards The Godfather` | Awards summary. |
| `!movie boxoffice Avatar` | Box-office value reported by OMDb; not necessarily worldwide gross. |
| `!movie imdb tt0816692` | Movie lookup by IMDb ID. |
| `!movie help` | Movie commands. |
| `!tv Breaking Bad` | TV series summary and season count when reported. |
| `!tv search Star Trek` | Search TV titles. |
| `!tv cast Yellowstone` | Available series credits. |
| `!tv seasons Breaking Bad` | Reported season count. |
| `!tv season Breaking Bad 1 --page 2` | Season episode listing, eight episodes per page. |
| `!tv episode Breaking Bad 1 1` | Specific episode summary, using season and episode numbers. |
| `!tv ratings The Sopranos` | Available series ratings. |
| `!tv plot Lost` | Series plot excerpt. |
| `!tv awards The Crown` | Series awards. |
| `!tv imdb tt0903747` | Series lookup by IMDb ID. |
| `!tv help` | TV commands. |
| `!cinema status` | Perform a real API lookup to verify key and connectivity. |
| `!cinema help` | All command groups and options. |

Add `--notice` to any command for private IRC NOTICE output. The original command is still visible in a public channel if typed there. No key is needed for help.

## Formatting and flood control

Cyan/bold headers, yellow titles and IMDb ratings, red Rotten Tomatoes, green Metacritic, orange awards and red errors. Information absent in the provider response is omitted or marked not reported. CinemaDB limits each reply to six UTF-8-safe IRC lines (350 bytes per line), with a configurable delay between lines. Summary replies use up to five lines. The same target can have only one active CinemaDB reply, and up to four targets can be processed concurrently. Repeated commands during the cooldown or active reply are silently ignored to avoid spam; wait for the previous reply to finish. Limnoria's normal global IRC throttle applies as well.

Owner settings (global unless noted):

| Setting | Default | Description |
| --- | --- | --- |
| `keyFile` | cinema-omdb.key | Relative to Limnoria data dir or absolute path. |
| `timeout` | 10 | HTTP timeout, clamped 2–30 seconds. |
| `messageDelay` | 2.0 | Delay between lines, 0–5 seconds. |
| `cooldown` | 8 | Per user/destination cooldown in seconds, 0–300. |
| `dailyLimit` | 950 | Process-local request attempt quota, resets at UTC midnight or on plugin reload; provider's own rate limit still applies. Ambiguous years can use two calls. |
| `enabled` | True | Per-channel command enablement. |
| `color` | True | Per-channel IRC formatting. |
| `relayFilter` | False | Optional per-plugin duplicate prevention. |

Examples:

```irc
!config supybot.plugins.CinemaDB.messageDelay 2.0
!config supybot.plugins.CinemaDB.cooldown 8
!config channel #example supybot.plugins.CinemaDB.color False
```

## Relay compatibility

If the universal RelayGuard plugin is already enabled for the destination linked channels, CinemaDB requires no additional relay rules. RelayGuard removes mirrored commands before plugin callbacks. For use without RelayGuard, CinemaDB has an optional local relay filter. Configure the correct Limnoria network identifiers and matching relay nickname/suffix for your installation, and explicitly list genuinely linked channels. For example:

```irc
!config supybot.plugins.CinemaDB.relayNetwork network-a
!config supybot.plugins.CinemaDB.relayNick RelayBot
!config supybot.plugins.CinemaDB.peerNetwork network-b
!config supybot.plugins.CinemaDB.peerNickSuffix |network-a
!config supybot.plugins.CinemaDB.relayChannels #example,#other
!config supybot.plugins.CinemaDB.relayFilter True
```

The filter requires the bot to be connected and joined to the corresponding channel on the origin network before suppressing its mirrored copy. PM commands are not filtered. These nickname rules are not an authentication mechanism.

## Data and licensing

The API provider is [OMDb](https://www.omdbapi.com/) by Brian Fritz, whose website states that content is available under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Follow the provider's [terms of use](https://www.omdbapi.com/legal.htm), rate limits and attribution requirements. This plugin uses the API rather than scraping IMDb, and does not imply endorsement by either service. Results are credited to OMDb; links are for the corresponding IMDb titles. The code is MIT licensed. Movie/TV records are not included in this distribution; only synthetic test fixtures are present. Data returned by the external API remains subject to provider terms.

## Tests

The test suite uses only synthetic responses and does not need a real API key:

```bash
limnoria-test --no-network --plugins-dir=plugins CinemaDB
```

After loading the plugin on your bot, run `!cinema status` to check the live provider with your own key.
