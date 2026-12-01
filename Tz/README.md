# Tz

Show local times and convert between cities or IANA time zones.

Load it as the bot owner with `!load Tz` after installing the plugin and any dependencies. Use your bot’s configured prefix in place of `!`.

Examples

- `!tz Tokyo`
- `!tz 8pm New York -> London`
- `!tz 2026-12-01 20:00 America/New_York -> Europe/London`

Tz needs an IANA time-zone database. Install your OS’s `tzdata` package or install Python `tzdata` in the bot’s environment. City lookups use Open-Meteo.
