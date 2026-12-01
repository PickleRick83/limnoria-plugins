# OilAndMiles for Limnoria

Look up car data in IRC with `!car`. The plugin replies on one line with a bold teal heading, the result, and the source. Usage and lookup errors have amber or red headings.

## Install on a Limnoria bot

1. As the bot owner, send `!config supybot.directories.plugins` in a private message to your bot to find its plugin directories.
2. Download and extract the repository source ZIP, then copy the whole `OilAndMiles/` folder into a configured plugin directory. The layout should be `plugins/OilAndMiles/plugin.py`.
3. Send `!load OilAndMiles` to your bot as the bot owner. Try `!car` and `!car code P0420`. Use your bot’s configured prefix.

Requires Python 3.10 or newer, Limnoria, and outbound HTTPS to `oilandmiles.com` and `api.nhtsa.gov`. The plugin uses Python's standard library and needs no API key.

## Commands

| Command | Result |
| --- | --- |
| `!car` or `!car help` | Available lookups. |
| `!car code P0420` | OBD-II code meaning and what the code alone can establish. |
| `!car codes catalyst` | Search the published code catalog. Omit the filter to browse. |
| `!car coolant 2017 Honda CR-V` | The coolant specification and owner’s manual named in the record. |
| `!car jobs brake` | Find repair job names. Omit the filter to list available jobs. |
| `!car cost timing-belt` | The published U.S. range for timing belt replacement across the vehicles priced for that job. |
| `!car cost timing-belt 2019 Acura TLX` | The parts-and-labor ranges for timing belt replacement on a 2019 Acura TLX 3.5L V6, with separate shop and dealer estimates. |
| `!car compare timing-belt 2019 Honda Odyssey / 2019 Honda Pilot` | Compare prices for the same repair on two listed vehicles. |
| `!car coverage 2017 Honda CR-V` | The first listed warranty program, with terms and engine requirements when supplied. Append `#2`, `#3`, and so on to see the others. |
| `!car complaints 2017 Honda CR-V` | Owner report count and the three most-reported components in the Oil & Miles dataset covering model years 2010–2025. |
| `!car topcodes` | Five codes most often mentioned in the separate Oil & Miles complaint dataset. |
| `!car recalls 2017 Honda CR-V` | The U.S. campaign count and up to three recent NHTSA campaigns. Append `#2`, for example, to view the second result. Check a specific VIN privately on NHTSA’s site. |
| `!car tools` | Lists the site shortcuts. |
| `!car light`, `!car symptom`, `!car oil`, `!car estimate`, `!car belt`, `!car vin`, `!car glossary` | Opens the corresponding Oil & Miles guide, calculator, or lookup. Enter a VIN on the linked website. |

Vehicle input starts with the year. You can use `YEAR MAKE / MODEL` to mark the boundary for a multiword make. The coolant specification lookup uses the provider’s catalog to resolve the spelling, and coverage and recall lookups recognize common variants such as `CRV` and `CR-V`.

A missing Oil & Miles record means the dataset has no matching entry. Warranty lookups show published program terms. Confirm eligibility by VIN through the manufacturer or dealer. Component counts may overlap because a single complaint can name more than one component.

## Repair prices

`!car cost` looks up **one repair job at a time**. `timing-belt` is the job name for timing belt replacement. Its estimate covers parts and labor for that job. To find another job, run `!car jobs` or filter the list with a keyword such as `!car jobs brake`, then pass a listed job name to `!car cost`.

Omit the vehicle for the published range across the cars priced for that job. Add `YEAR MAKE MODEL` for vehicle-specific independent shop and dealer estimates. Oil & Miles may publish prices for only a few vehicles per repair. If the requested car has no listing, the bot reports that the vehicle-specific price is unavailable. If multiple versions match, add the engine or trim shown in the reply.

## Relay configuration

In configured channels, the plugin ignores commands delivered by the relay. The bot replies to the original command on the originating network, and the bridge can carry that reply to the other side.

Set these options under `supybot.plugins.OilAndMiles` as the bot owner. Use your bot’s Limnoria network names.

| Option | Purpose |
| --- | --- |
| `relayChannels` | Comma-separated channels where the filter applies. |
| `dalnetNetworks` | Network names where a single bridge nickname delivers mirrored messages. |
| `dalnetRelayNick` | Bridge nickname to ignore on those networks. |
| `systemhaltNetworks` | Network names where mirrored senders have a nickname suffix. |
| `systemhaltRelaySuffix` | Nickname suffix to ignore on those networks. |

The included defaults apply in `#engineering`. They match `SH-Link` on `dalnet` and nicks ending in `|DALnet` on `system` or `systemhalt`. Matching is case-insensitive.

With a bridge configured, test by sending `!car code P0420` from a local nick on each side. Each command should produce one reply on its originating network and one relayed copy across the bridge.

## Test and distribute

```sh
supybot-test --no-network ./OilAndMiles
```

The tests cover IRC command dispatch, formatting, source links, and both directions of relay suppression.

Plugin code is [MIT licensed](LICENSE). The plugin credits the [Oil & Miles API](https://oilandmiles.com/developers) and [datasets](https://oilandmiles.com/data) under CC BY 4.0 and links to the relevant source. U.S. recall campaigns come from [NHTSA](https://www.nhtsa.gov/recalls).
