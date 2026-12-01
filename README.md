# Limnoria Plugins

Six independently installable plugins originally built for Flux, the SystemHalt IRC bot.

| Plugin | Command | What it does |
| --- | --- | --- |
| [Geomag](Geomag/) | `!geomag` | Latest total magnetic field strength in nT and observation time in UTC for Boulder (BOU), Belsk (BEL), and Canberra (CNB), via the British Geological Survey's INTERMAGNET data service. |
| [Quake](Quake/) | `!quake` | Three most recent worldwide earthquakes of magnitude 1.0 or higher from USGS, with magnitude, location, and UTC time. |
| [Tz](Tz/) | `!tz` | Look up a city's local time or convert between cities and IANA time zones. City lookups use Open-Meteo geocoding. |
| [UnitConvert](UnitConvert/) | `!convert` | Convert temperature, distance, weight, storage sizes, and transfer rates offline. |
| [Volcano](Volcano/) | `!volcano` | Weekly global activity, continuing eruptions, and volcano lookups using Smithsonian and USGS data. |
| [WhoAlerts](WhoAlerts/) | `!whoalerts` | The three latest WHO Disease Outbreak News bulletins, with an option to open a specific item. |

## Requirements

- A working [Limnoria bot](https://docs.limnoria.net/use/install.html) and a bot owner account.
- Python 3.10 or newer, or the higher minimum required by your Limnoria version.
- Internet access from the bot for live data lookups. UnitConvert runs offline. These plugins use public endpoints without API keys.
- Tz needs an IANA time-zone database. Install your OS's `tzdata` package or install the Python `tzdata` package in the same environment as Limnoria if your OS does not supply the database.

## Install

Download the source from **Code → Download ZIP** on GitHub and extract it. Copy the plugin folders you want into your bot's configured plugin directory. If you are unsure which directory to use, check `supybot.directories.plugins` in the bot's configuration or ask the bot owner to run `!config supybot.directories.plugins` privately.

Each folder must remain directly inside a plugin directory. For example, Limnoria should see `plugins/Geomag/plugin.py` and `plugins/Geomag/__init__.py`.

Sign in as the bot owner and load the plugins you copied. These examples use `!` as the command prefix. Use the prefix configured on your bot.

```text
!load Geomag
!load Quake
!load Tz
!load UnitConvert
!load Volcano
!load WhoAlerts
```

## Examples

| Command | Result |
| --- | --- |
| `!geomag` | Latest readings from the three observatories. |
| `!quake` | Latest qualifying USGS earthquakes. |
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

## Troubleshooting

- **Plugin not found** — Check the configured directory, the folder name's capitalization, and whether the plugin files are one level below that directory.
- **Command is ambiguous** — Qualify it with the plugin name, for example `!unitconvert convert 72 F to C`.
- **Live data unavailable** — Check the bot log and outbound HTTPS access. External providers can also be temporarily unavailable.
- **Upgrading** — Replace the old plugin folder with the updated copy, then use `!reload <PluginName>` as the bot owner.

When reporting a problem, include the plugin name, the command you tried, your Python and Limnoria versions, and any relevant log lines with private data removed.

## License

[MIT](LICENSE). The license covers the plugin code. Data providers publish their own terms for their services and data.
