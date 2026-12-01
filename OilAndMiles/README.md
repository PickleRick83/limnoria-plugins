# OilAndMiles for Limnoria

Look up car data in IRC with `!car`. Flux replies on one line with a bold teal heading, the result, and the source. Usage and lookup errors have amber or red headings.

## Install on Flux

1. Ask Flux for its plugin directories with `!config supybot.directories.plugins` in a private message as the bot owner.
2. Unzip the release and copy the whole `OilAndMiles/` folder into a configured plugin directory. The layout should be `plugins/OilAndMiles/plugin.py`.
3. Send `!load OilAndMiles` to Flux as the bot owner. Try `!car` and `!car code P0420`.

Requires Python 3.10 or newer, Limnoria, and outbound HTTPS to `oilandmiles.com` and `api.nhtsa.gov`. The plugin uses Python's standard library and needs no API key.

## Commands

| Command | Result |
| --- | --- |
| `!car` or `!car help` | Available lookups. |
| `!car code P0420` | OBD-II code meaning and what the code alone can establish. |
| `!car codes catalyst` | Search the published code catalog. Omit the filter to browse. |
| `!car coolant 2017 Honda CR-V` | The coolant specification and owner’s manual named in the record. |
| `!car jobs brake` | Find repair job names. Omit the filter to list available jobs. |
| `!car cost timing-belt` | The published range across vehicles priced by the site. |
| `!car cost timing-belt 2019 Honda Odyssey` | The listed independent-shop and dealer ranges for that vehicle. Add the engine or trim when prompted. |
| `!car compare timing-belt 2019 Honda Odyssey / 2019 Honda Pilot` | Compare prices for the same repair on two listed vehicles. |
| `!car coverage 2017 Honda CR-V` | The first listed warranty program, with terms and engine requirements when supplied. Append `#2`, `#3`, and so on to see the others. |
| `!car complaints 2017 Honda CR-V` | Owner report count and the three most-reported components in the Oil & Miles dataset covering model years 2010–2025. |
| `!car topcodes` | Five codes most often mentioned in the separate Oil & Miles complaint dataset. |
| `!car recalls 2017 Honda CR-V` | The U.S. campaign count and up to three recent NHTSA campaigns. Append `#2`, for example, to view the second result. Check a specific VIN privately on NHTSA’s site. |
| `!car tools` | Lists the site shortcuts. |
| `!car light`, `!car symptom`, `!car oil`, `!car estimate`, `!car belt`, `!car vin`, `!car glossary` | Opens the corresponding Oil & Miles guide, calculator, or lookup. Enter a VIN on the linked website. |

Vehicle input starts with the year. You can use `YEAR MAKE / MODEL` to mark the boundary for a multiword make. The coolant specification lookup uses the provider’s catalog to resolve the spelling, and coverage and recall lookups recognize common variants such as `CRV` and `CR-V`.

Repair prices are published estimates in the currency and market shown. A missing Oil & Miles record means the dataset has no matching entry. Warranty lookups show published program terms, with eligibility confirmed by VIN through the manufacturer or dealer. Component counts may overlap because a single complaint can name more than one component.

## DALnet and SystemHalt relay

Flux answers on the network where the command originated. The relay carries that reply to the other side. In `#engineering`, the plugin ignores commands from these bridge senders before making any request.

| Limnoria network name | Mirrored sender |
| --- | --- |
| `dalnet` | `SH-Link` |
| `system` or `systemhalt` | A nick ending in `\|DALnet` |

These defaults are case-insensitive and scoped to `#engineering`. If you bridge another channel with the same sender rules, set the comma-separated list as the bot owner. The list replaces the default, so include `#engineering` if it should stay enabled.

```text
!config supybot.plugins.OilAndMiles.relayChannels #engineering, #example
```

The network names, bridge nickname, and suffix can also be adjusted through `dalnetNetworks`, `systemhaltNetworks`, `dalnetRelayNick`, and `systemhaltRelaySuffix` under `supybot.plugins.OilAndMiles`.

To test with the live bridge, send `!car code P0420` in `#engineering` from a native DALnet nick, then from a native SystemHalt nick. For each command, expect one native Flux reply on its originating network and one relayed copy on the other. The exact appearance of the relayed copy depends on relay and client formatting settings.

## Test and distribute

```sh
supybot-test --no-network ./OilAndMiles
```

The tests cover IRC command dispatch, formatting, source links, and both directions of relay suppression. After testing on Flux, copy `OilAndMiles/` into the root of the plugin repository.

Plugin code is [MIT licensed](LICENSE). The plugin credits the [Oil & Miles API](https://oilandmiles.com/developers) and [datasets](https://oilandmiles.com/data) under CC BY 4.0 and links to the relevant source. U.S. recall campaigns come from [NHTSA](https://www.nhtsa.gov/recalls).
