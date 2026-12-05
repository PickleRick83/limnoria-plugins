# HamRadio 1.1.0

Amateur radio tools for Limnoria. Python 3.10+; no API keys required. All commands work with the standard library except optional ISS position and pass calculations, which require Skyfield.

## Installation

Extract the ZIP from your bot's working directory (the archive includes plugins/HamRadio).
Load the plugin using `!load HamRadio` as the bot owner. Use `!ham help`.

## Commands

| Command | Function |
|---|---|
| `!ham` / `!ham summary` / `!ham propagation` | Solar flux, planetary Kp and current NOAA storm scales |
| `!ham solar` | 10.7 cm solar flux index in sfu |
| `!ham kp` | Latest planetary Kp measurement |
| `!ham wind` | Solar wind speed and magnetic field Bz/Bt |
| `!ham blackout` | Current geomagnetic (G), radio blackout (R) and solar radiation (S) scales |
| `!ham forecast` | NOAA three-day storm/blackout probability outlook |
| `!ham bands` | HAMQSL day/night HF band estimates |
| `!ham call W1AW` | U.S. callsign record status, type, license class and expiry when available |
| `!ham grid FN31PR` | Maidenhead grid-center coordinates (2, 4, 6 or 8 characters) |
| `!ham distance FN31 IO91` | Great-circle distance and initial true bearing between grid centers |
| `!ham antenna 14.2` | Free-space wavelength, approximate half-wave dipole and quarter-wave element lengths |
| `!ham wavelength 146.52` | Alias for antenna |
| `!ham phonetic W1AW` | Phonetic spelling |
| `!ham qcode QTH` | Common amateur-radio Q-code meaning |
| `!ham repeaters` | Link to the RepeaterBook web directory (not an API lookup) |
| `!ham dx [band] [mode] [page]` | Recent DX cluster spots |
| `!ham pota [band] [mode] [page]` | Recent on-air park activations |
| `!ham sota [band] [mode] [page]` | Recent summit spots |
| `!ham spots [band] [mode] [page]` | Combined spot feed |
| `!ham ft8 [band] [page]` | FT8 spots |
| `!ham ft4 [band] [page]` | FT4 spots |
| `!ham psk W1AW [mode]` | Recent PSK Reporter reception reports (FT8 default) |
| `!ham alerts` | Latest NOAA-issued notices from past 72 hours |
| `!ham sat` | Supported satellite names |
| `!ham sat ISS` | Current orbital elements summary |
| `!ham iss` | Estimated ISS geographic subpoint (requires Skyfield) |
| `!ham passes FN31 ISS` | Next complete passes above 10° during next 24 hours (requires Skyfield) |
| `!ham contests` | Contest-calendar directory links |
| `!ham worldcall` | International callbook links |
| `!ham status` | Check availability of NOAA solar data (possibly cached) |
| `!ham help` | Command list |

Append `--notice` to a command to receive the response privately by NOTICE. The
original command remains visible if entered in a public channel.

## Data sources and limitations

- NOAA SWPC: https://www.swpc.noaa.gov/content/data-access and
  https://services.swpc.noaa.gov/products/. Solar flux, Kp, wind speed and wind
  magnetic field carry their individual observation times; G/R/S data and
  forecasts are the provider's published values. Solar flux refresh cache:
  15 minutes; other NOAA products: 5 minutes. Both old array/header and modern
  object-based observation responses are supported.
- HAMQSL (N0NBH): https://www.hamqsl.com/solar.html, hourly XML feed. Cache
  successful responses and failures for one hour as requested by the provider.
  Band estimates are generalized, not a path-specific prediction. If the
  feed is inaccessible, other commands remain available.
- Callook: https://callook.info/api_reference.php (U.S. callsigns).
  Cache for one hour. No names, residential addresses, coordinates, FRNs or
  other personal information are displayed or retained in cache. A record
  returned by the provider does not prove current operating privileges.
- RepeaterBook: https://www.repeaterbook.com/. Web directory link only.
  A future live repeater lookup requires provider API access.
- Dipole estimate: 468/f(MHz) feet; quarter-wave element: 234/f(MHz) feet.
  Reference: https://www.arrl.org/single-band-dipoles. Real antennas should be
  trimmed and tuned. Calculations do not authorize transmission on any frequency.

HTTPS, bounded provider responses, 8-second fetch timeout and a bounded
in-memory cache are used. Provider errors are handled without exposing
internal tracebacks. This plugin never transmits RF or controls radio equipment.

## Expanded activity feeds

Examples: `!ham dx 20m CW`, `!ham pota 40m SSB`, `!ham sota 2m`,
`!ham ft8 20m 2`. Five spots per page. Pages are filtered from the latest
shared snapshots and can change when refreshed; they are not historical
archives or complete reception surveys. Frequency-band filters are for
spot browsing, not authorization to transmit in any jurisdiction.

- POTA: https://docs.pota.app/api/index.html — official activator feed,
  cached one minute; skip expired, QRT and invalid records when indicated.
- SpottedHam: https://www.spottedham.com/ham-radio-spot-feed-api.php —
  one shared snapshot of at most 200 latest spots, cached one minute.
  DX, SOTA and digital activity commands filter this snapshot locally.
  Each spot credits SpottedHam and links to its board. No paid key or
  account is needed. Provider limits are respected by a shared cooldown.
- PSK Reporter: https://beta.pskreporter.info/pskdev — on-air reception
  report lookup for a submitted sender callsign, one hour lookback,
  at most 100 returned records, five newest displayed. Default mode FT8,
  optional FT4, PSK31 or JS8. No observer locator coordinates shown.
  Only one fresh lookup across the plugin per five minutes; identical
  requests are served from cache. This reports received radio signals,
  not a guarantee of a completed QSO. Avoid posting sensitive information.
- NOAA notices: `!ham alerts` shows up to four recent issued messages,
  with UTC issue times. These are not necessarily active warnings.
  No unsolicited announcements are enabled.
- WA7BNM and ARRL contest calendars and international callbooks are
  provided as web links, not scraped APIs. Callook remains a U.S. API.

## Satellite tools

`!ham sat ISS` returns CelesTrak orbital epoch, inclination and period.
Known objects: ISS, AO-7, AO-91, AO-92, FO-29, SO-50 and RS-44. These
are catalog entries, not confirmation of a working amateur transponder.

For `!ham iss` and `!ham passes FN31 ISS`, install Skyfield into the
same Python environment as the Limnoria process, e.g.:

```bash
python -m pip install skyfield
```

If Limnoria was installed via pipx, use `pipx inject limnoria skyfield`
instead, then restart or reload the bot as needed. Do not use a system
Python environment different from the bot's. Satellite predictions use
Skyfield SGP4 and its bundled time data; no additional ephemeris download.
The observer is the provided grid center, at zero elevation. The command
returns at most three complete passes above 10° in a 24-hour window,
omitting partial passes at the beginning/end. Predictions are approximate
and not a statement of radio availability, visible illumination or local
obstructions. Elements older than seven days are not used for prediction.

CelesTrak: https://celestrak.org/NORAD/documentation/gp-data-formats.php
and https://celestrak.org/usage-policy.php. Uses only explicitly supported
objects, CSV and compression, at least two hours between downloads of
each object. On a provider error, all CelesTrak queries are paused until
the owner investigates and reloads. No automatic retry or redirect.

## Optional relay filtering

Normally every bot installation responds to local commands. If you operate
one bot on both sides of an IRC relay, suppress known incoming relay copies:

```text
!config supybot.plugins.HamRadio.relayChannel #example
!config supybot.plugins.HamRadio.relayNetwork network-a
!config supybot.plugins.HamRadio.relayNick RelayBot
!config supybot.plugins.HamRadio.peerNetwork network-b
!config supybot.plugins.HamRadio.peerNickSuffix |network-a
!config supybot.plugins.HamRadio.relayFilter True
```

Replace illustrative values with your actual relay configuration. This is
incoming-command suppression; outbound relay routing remains the responsibility
of the existing relay plugin. All public response headings begin with HamRadio
after IRC formatting is stripped. Do not relay private notices.

Per-channel enable/disable: `!config channel #example supybot.plugins.HamRadio.enabled False`.

## Testing

Run `python3 -m unittest test_hamradio test_expansion -v` inside the plugin directory.
42 tests pass with Skyfield installed; its calculation test is skipped
when the optional dependency is absent. Tests use mock provider responses,
sample orbital elements and a minimal Limnoria adapter, not real IRC or
API network calls. NOAA, Callook and official POTA response structures
were checked against public endpoints. SpottedHam, PSK Reporter and
CelesTrak implementations follow documented response formats. HAMQSL,
SpottedHam, PSK Reporter and CelesTrak require live confirmation on the
deployment host.
