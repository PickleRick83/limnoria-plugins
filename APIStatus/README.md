# APIStatus

Check how APIzone’s independent probes see a public API. APIStatus works with Limnoria and uses the provider’s public JSON catalog.

## Install

Copy the `APIStatus/` folder into a configured Limnoria plugin directory. As the bot owner, run `!load APIStatus`. Use your bot’s configured prefix in place of `!`.

APIStatus requires Python 3.10 or newer, Limnoria with its built-in Misc plugin, and outbound HTTPS to `apizone.io`. It uses Python’s standard library. APIzone’s public API requires no key.

## Commands

| Command | Reply |
| --- | --- |
| `!apistatus list` | The first 25 of 50 featured services. |
| `!more` | The remaining 25 services, ending with `full catalog @ https://apizone.io/`. |
| `!apistatus github` | GitHub’s API status and last check time. |
| `!apistatus open-meteo` | Open-Meteo’s API status and last check time. |

A direct lookup accepts a service name or identifier from the [APIzone catalog](https://apizone.io/). The service name and status tag are bold. Operational is green, Degraded is orange, Down is red, and Unknown is gray. Down replies include a link to the service’s APIzone status page. Operational and Degraded replies include latency when available.

The plugin shares one catalog cache across channel requests and refreshes it at most once a minute. A failed query returns a provider error. APIzone status describes its own public probes. The bot’s credentials and network path can produce different results.

The list uses Limnoria’s built-in continuation queue. If you run an IRC bridge, review the relay-origin rules in `plugin.py` for your network and channel names.

Data comes from [APIzone](https://apizone.io/api-docs). Plugin code is covered by the [MIT license](LICENSE).
