# NetPrivacy 1.0.0

A Limnoria plugin for noncommercial public IP network metadata using the
[HackMyIP API](https://hackmyip.com/api). No API key or external Python dependencies.
IPv4 and IPv6 are supported.

## Installation

Extract the NetPrivacy directory into Limnoria's plugins directory. Before loading,
create `netprivacy-protected.txt` inside Limnoria's configured data directory
(default: `data/` relative to the bot's working directory). Put every public IP
address used by your bot/server on its own line. IP lookups fail closed if the file
is absent, empty or invalid. Keep it updated for new addresses. No startup probe
or automatic caller-IP lookup is performed. Then issue `!load NetPrivacy`.

## Commands

| Command | Description |
|---|---|
| `!netpriv` or `!netpriv help` | Help |
| `!netpriv ip 8.8.8.8` | Network metadata, as public channel replies |
| `!netpriv ip 8.8.8.8 --notice` | Same output as private IRC NOTICE |
| `!netpriv status` | Fresh availability check using a public DNS resolver |
| `!netpriv email` | Private NOTICE with the provider's email self-check link |

IP results show region, country, ASN, ISP, organization and hosting/proxy/mobile
flags when available. A small predefined set of well-known public DNS resolvers
also displays approximate city, postal code, coordinates and timezone. Precise
geographic fields are not retained or displayed for other addresses. Provider
classifications are estimates and do not establish misconduct.

The email command does not submit any email address or retrieve personal breach
records. Users may check their own email using the provider's private self-check.
The plugin never verifies ownership of email addresses; therefore it does not
fetch detailed breach reports. Do not type personal email addresses into IRC.

## Config

- `supybot.plugins.NetPrivacy.cacheSeconds`: 300 (bounded to 0–3600).
- `supybot.plugins.NetPrivacy.relayFilter`: enabled by default.
- `relayChannel`, `relayNetwork`, `relayNick`, `peerNetwork`, and
  `peerNickSuffix`: configurable relay echo matching settings.
  Disable the filter if not applicable. Private NOTICE targets the local
  requesting nick only; never relay private notices. The external relay must
  allow the public headings "NetPrivacy IP", "NetPrivacy Location",
  "NetPrivacy Geolocation", "NetPrivacy Network", "NetPrivacy Classification",
  "NetPrivacy API", "NetPrivacy Help" and "NetPrivacy Error" where appropriate.
- Cache is memory-only, limited to 128 items. Single-request cooldown of three
  seconds prevents bursts to the provider. No bulk queries, retries, user
  tracking, automatic bans, or disclosure of configured protected addresses.

## Testing

From the plugin directory run `python3 -m unittest test_client -v`.
These are offline unit tests; live API availability depends on the provider.
