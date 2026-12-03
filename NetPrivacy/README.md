# NetPrivacy 1.1.0

A Limnoria plugin for noncommercial public IP network metadata using the
[HackMyIP API](https://hackmyip.com/api). No API key or external Python dependencies.
IPv4, IPv6 and public DNS records are supported.

## Installation

Extract the NetPrivacy directory into Limnoria's plugins directory. Before loading,
create `netprivacy-protected.txt` inside Limnoria's configured data directory
(default: `data/` relative to the bot's working directory). Put every public IP
address used by your bot/server on its own line. IP and DNS lookups fail closed if the file
is absent, empty or invalid. Keep it updated for new addresses. No startup probe
or automatic caller-IP lookup is performed. Then issue `!load NetPrivacy`.

## Commands

| Command | Description |
|---|---|
| `!netpriv` or `!netpriv help` | Help |
| `!netpriv ip 8.8.8.8` | Network metadata, as public channel replies |
| `!netpriv ip 8.8.8.8 --notice` | Same output as private IRC NOTICE |
| `!netpriv domain example.com` | Resolve public A and AAAA records |
| `!netpriv dns example.com MX` | Look up a specified public DNS record type |
| `!netpriv dns example.com AAAA --notice` | DNS results by private IRC NOTICE |
| `!netpriv status` | Fresh availability check using a public DNS resolver |
| `!netpriv email` | Private NOTICE with the provider's email self-check link |

IP results show region, country, ASN, ISP, organization and hosting/proxy/mobile
flags when available. A small predefined set of well-known public DNS resolvers
also displays approximate city, postal code, coordinates and timezone. Precise
geographic fields are not retained or displayed for other addresses. Provider
classifications are estimates and do not establish misconduct.

DNS lookups support A, AAAA, MX, NS, TXT, CNAME, CAA and SOA. `domain` returns
A and AAAA results without automatically chaining into IP geolocation.
Results include record data and TTL where available, capped at five records per
type. Nonpublic IPs and responses containing configured protected IPs are not
displayed. DNS responses may be cached and reflect the provider’s resolver.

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
  "NetPrivacy DNS", "NetPrivacy API", "NetPrivacy Help" and "NetPrivacy Error" where appropriate.
- Cache is memory-only, limited to 128 items. Three-second cooldown between uncached commands
  prevents bursts to the provider. Domain is a bounded two-record-type query. No bulk queries, retries, user
  tracking, automatic bans, or disclosure of configured protected addresses.

## Upgrade

Replace the previous plugin directory with these files and restart the bot,
so the imported helper module is refreshed. Keep the existing protected-address
file. No new configuration or dependencies are required.

## Testing

From the plugin directory run `python3 -m unittest test_client test_dns -v`.
These are offline unit tests; live API availability depends on the provider.
