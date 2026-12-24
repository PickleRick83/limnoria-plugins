# SantaTracker 1.1.0 for Limnoria

A fictional, entirely offline Santa tracker for IRC. Use `!santa` to request
a fresh update. It does not connect to NORAD, GPS, or any external service.

## Christmas colors

Red and green bold tracker header, gold location, green preparation status,
red flight status, readable default-color activity text, and green homecoming
message. Standard IRC color codes work in clients including HexChat, unless
a network/channel or client strips formatting.

Colors are enabled by default. To disable or re-enable them as an authorized owner:

```text
!config supybot.plugins.SantaTracker.colors False
!config supybot.plugins.SantaTracker.colors True
```

## Christmas schedule

All schedule boundaries use America/New_York (EST at Christmas).
- December 1 through 9:59:59 PM EST on December 24: Santa is preparing at the North Pole.
- 10:00 PM EST on December 24: the sleigh departs on a fictional westward tour.
- 10:00 PM through 4:59:59 AM: 73 named places around the world, moving approximately every 5 minutes 45 seconds.
- 5:00 AM EST on December 25: Santa is home by the fireplace, drinking hot chocolate.
- After his return, the cozy home message remains until December 1 of the following year.

The English-language activity and detail combinations are shuffled separately
for the preparation and travel phases. There are 600 preparation combinations
and 1,380 travel combinations, shared across channels and networks on the same
bot instance. No exact combination repeats within a phase before the pool is
exhausted. If the whole pool is consumed, each subsequent full message gets a
unique update number. Individual activities and details will recur in different
combinations. The final home message intentionally stays fixed.

The SQLite file `SantaTracker.sqlite3` in Limnoria's configured data directory
preserves the sequence across plugin reloads and bot restarts. Keep this file
if you want the tracker to remember which reports it has already sent.

## Installation

Download [SantaTracker-1.1.0.zip](dist/SantaTracker-1.1.0.zip) from this
repository or copy the SantaTracker source folder into your configured
Limnoria plugin directory. Extract the archive so that
`plugins/SantaTracker/plugin.py` exists. For example, from your bot's
plugin directory:

```bash
unzip /path/to/SantaTracker-1.1.0.zip
python3 -m compileall -q SantaTracker
python3 SantaTracker/test_tracker.py
```

In the bot's IRC channel or a PM, as an authorized owner:

```text
!load SantaTracker
!santa
```

No service restart is required for the initial load. If your bot has a command
name collision, use `!SantaTracker santa`. The plugin requires Python 3.9+
and the system's IANA timezone database (Debian's tzdata package); no extra
pip packages or API keys are required.

## Tests

The included standalone tests verify the Christmas schedule and phase boundaries,
the complete route, non-repeating activity/detail pairs, persistence via SQLite,
concurrent calls, and IRC-safe line lengths and color formatting. A Limnoria runtime is needed to test
actual command dispatch on your bot.

## License

MIT; see [LICENSE](LICENSE).
