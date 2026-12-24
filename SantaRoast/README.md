# SantaRoast 1.0.0

Playful, offline Christmas-themed roasts for Limnoria IRC bots. No API keys,
network requests or extra dependencies. The plugin runs year-round.

## Commands

Assuming a `!` command prefix:

| Command | Action |
| --- | --- |
| `!santaroast` | Roast yourself from the general bank. |
| `!santaroast Barry` | Roast Barry if present in the same channel. |
| `!santaroast tech Barry` | Technical roast: Linux, Windows, networking, IRC or sysadmin. |
| `!santaroast elf Barry` | Workshop roast. |
| `!santaroast brutal Barry` | Extra sarcastic, but still playful. |
| `!santaroast grinch Barry` | Grinch-style roast. |
| `!santaroast categories` | Privately list categories. |
| `!santaroast stats` | Privately show this channel's total and your sent/received counts. |
| `!santaroast top` | Privately display the channel's five most roasted nicks. |
| `!santaroast optout` | Prevent others from targeting your current nickname on this network. |
| `!santaroast optin` | Remove your opt-out. |
| `!santaroast version` | Version and total joke combinations. |

Styles: christmas, linux, windows, networking, irc, sysadmin, elf, grinch,
reindeer and brutal. General chooses from all except brutal; tech draws from
the five technical styles. Supply a category followed by a nick to target
a member whose nick happens to be a reserved word, e.g. `!santaroast general elf`.

There are 120 original opening roast lines and 100 category-matched follow-up
lines, yielding 1,200 unique combinations. Used combinations are stored per
network and shared across category aliases. After all combinations available
to a selected category or alias have been used, that pool can be recycled.
Individual opening and follow-up lines may appear in other combinations.

In a private message, you can only roast yourself. A member must be present
in the current channel to be targeted. There are no automatic roasts or
unsolicited private roast messages. Opt-outs are nickname-based, not
NickServ-account-based; they are not shared between networks or across nick
changes. Stats are scoped to the current network and channel (or private
scope); they track nicknames and counts, not hostmasks or message contents.
Cooldowns and errors are delivered privately to avoid channel noise.

## Configuration

Colors and channel participation are on by default. The default anti-flood
limits are 15 seconds per requesting nick, 45 seconds per targeted nick
(across channels on a network), and 5 seconds per channel. The owner can
adjust them; 0 disables that timer.

```text
!config supybot.plugins.SantaRoast.userCooldown 15
!config supybot.plugins.SantaRoast.targetCooldown 45
!config supybot.plugins.SantaRoast.channelCooldown 5
!config channel #engineering supybot.plugins.SantaRoast.enabled False
!config channel #engineering supybot.plugins.SantaRoast.enabled True
!config channel #engineering supybot.plugins.SantaRoast.colors False
```

The data file `SantaRoast.sqlite3` is created in the configured Limnoria data
directory. Keep it to retain history, opt-outs and stats through restarts.

## Installation

Download [SantaRoast-1.0.0.zip](https://github.com/PickleRick83/limnoria-plugins/blob/main/SantaRoast/dist/SantaRoast-1.0.0.zip) or copy the source folder into your configured plugin directory. Extract the ZIP into the bot's configured plugins directory so that
`plugins/SantaRoast/plugin.py` exists. Then run the offline tests:

```bash
python3 SantaRoast/test_roast.py
python3 SantaRoast/test_adapter.py
```

Load as the bot owner in IRC:

```text
!load SantaRoast
!santaroast version
!santaroast
```

Initial load does not require a restart. Test two different nicks after the
cooldown, then try `!santaroast stats` and `!santaroast top`.

Tests cover the bank, category aliases, SQLite persistence, concurrent
selection, validation, cooldowns, opt-outs, statistics, color formatting,
and IRC command behavior using a lightweight simulated Limnoria adapter.
The adapter simulation is not a substitute for testing the actual bot.

## License

MIT; see [LICENSE](LICENSE).
