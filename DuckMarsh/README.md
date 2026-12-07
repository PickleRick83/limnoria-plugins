# DuckMarsh 2.1.1

An original multiplayer IRC arcade marsh game for Limnoria. The game has
fictional wildlife encounters, a virtual economy, collection goals, equipment,
weather and daytime cycles. All tokens, coins, equipment effects and
probabilities are game-only abstractions. No API, additional Python dependency,
external service or real-money purchase is required.

## Install or upgrade

Download the repository using GitHub **Code → Download ZIP**, or clone it. Copy the complete `DuckMarsh/` folder into your bot's configured plugin directory. A standalone release archive, if available, can also be extracted from your bot's working directory.

If upgrading, first stop active games and unload DuckMarsh in IRC, back up
the old plugin folder and the SQLite player database, then extract the
archive. Keep the existing `DuckMarsh.sqlite3` in Limnoria's data directory.
Version 2 migrates older player JSON on read and persists the new structure
on the next saved action. Existing XP (formerly points), coins, ammo,
catches, misses, penalties, upgrades, streaks and leaderboard events remain.
The old focus, lens, kit and satchel upgrades become sights, camera,
rescuekit and magazine. Old profiles receive 18 standard reserve rounds.
A genuinely new profile receives 50 coins plus 6 loaded and 18 reserve
standard rounds. Do not downgrade an upgraded database without restoring
its backup.

In IRC as a bot owner:

```irc
!load DuckMarsh
!duck help
!duck status
```

Start in the destination channel as an operator or bot owner:

```irc
!duck start
```

The first encounter spawns after roughly 8 seconds. Further encounters
spawn automatically 600–3600 seconds (10–60 minutes) after the previous encounter finishes;
each bird remains for 90 seconds by default. `!duck stop` disables spawning
and keeps player progress. `!duck spawn` forces an encounter when enabled and
idle. Enabled state survives normal configuration flushes and restarting
the bot; active encounters and lure effects do not.

## Artwork and examples

Original decorative text artwork uses IRC color and bold by default:

```text
<bot> ¸.·°~°·.¸¸.·°~°·.¸ \_(')> QUACK!
<Rick> !bang
<bot> DuckMarsh CATCH | BANG! Rick caught Pond duck! [COMMON] +100 XP | +12 coins | Ammo 5/6
<bot> Pond duck flies away! °·.¸¸.·°~°·.¸¸.·°
<Rick> !buy sunglasses
<bot> DuckMarsh SHOP | Rick bought Sunglasses for 75 coins and equipped it | Balance: 25
<Rick> !reload
<bot> DuckMarsh RELOAD | Rick loaded 1 standard rounds | Ammo 6/6 | Reserve 17 | Ready in 8s.
```

The trail is blue, bird green or gold for rare creatures, and QUACK! bold
green. Escape messages include a matching original trail. Both automatic
spawn and escape messages are single, unprefixed IRC lines. Successful
shots identify the duck and its rarity. The spawn art never names the species;
a player with equipped binoculars can identify it using `!duck status`.
Special encounters have short cues rather than long announcements:
QUACK! = duck, PEEP! = stranded duckling (rescue), CHIRP! = protected bird
(photo), and ... = wooden decoy (photo).

## Encounters and special events

| Species | Rarity | Best action | Base XP | Coins |
|---|---|---|---:|---:|
| Pond duck | Common | bang | 100 | 12 |
| Reed dart | Uncommon | bang | 160 | 18 |
| Duskwing | Rare | bang | 240 | 25 |
| Ambercrest | Legendary | bang | 500 | 50 |
| Wooden decoy | Common | photo | 70 | 8 |
| Sanctuary bird | Uncommon | photo | 180 | 22 |
| Stranded duckling | Uncommon | rescue | 250 | 28 |
| Moonveil | Rare | bang | 350 | 35 |
| Prismwing | Mythic | bang | 1000 | 100 |

Photograph ordinary ducks for half their base XP and coins (small minimums).
Sanctuary visitors and decoys reward photography; ducklings require rescue.
Shooting these three encounter types consumes a round, loses up to 10 coins,
and resets the streak, but does not remove XP or block other players from
completing the encounter. A miss costs a round. It may lead to a fleeing bird;
the next bird in a flock is announced immediately, otherwise normal spawn
timing resumes. A successful interaction resolves only the current bird.
Typical flock size is two or three birds; each new bird gets its own
configured encounter timer.

UTC phase: Dawn 05:00–06:59, Day 07:00–17:59, Dusk 18:00–20:59 and
Night 21:00–04:59. Weather is randomized at spawn. Moonveil is more likely at
night. A randomly chosen Golden Hour encounter grants 25% additional XP and
coins; it is more likely at dawn/dusk. Every third consecutive successful
interaction gives a 25 XP streak bonus. Equipment may affect arcade
probabilities or reward bonuses. They are fictional, not ballistic models.

## Short commands

| Command | Function |
|---|---|
| `!bang` | Attempt a catch. |
| `!photo` | Photograph the current visitor. |
| `!rescue` | Rescue the current stranded duckling. |
| `!reload` | Load selected ammunition from reserves. |
| `!shop` | List shop categories. |
| `!shop ammo` | Ammunition packs. |
| `!shop guns` | Gun accessories and maintenance. |
| `!shop gear` | Field equipment. |
| `!shop bait` | Bait, duck calls and decoys. |
| `!buy <item> [quantity]` | Buy equipment or consumables. |
| `!inventory` | Inventory, selected ammo, condition and equipped items. |
| `!equip <item>` | Switch to previously owned equipment or ammo. |
| `!unequip <item>` | Remove an equipped accessory without losing it. |
| `!use <item>` | Use bait, an equipped lure or a cleaning kit. |
| `!balance` | Coins, XP, level and next level. |
| `!clean` | Clear a jam and restore condition. |
| `!call` | Activate your equipped duck call. |

Bare `!reload` is deliberately redirected only in enabled game channels
(including configured shared peers) using the actual Limnoria command prefix.
It does not register a global reload command. `!reload PluginName`,
`!owner reload PluginName`, `!config reload`, private messages and disabled
channels continue on the normal bot command path. `!inventory` is similarly
scoped to avoid overriding a separate bot plugin's inventory command outside
the game. The old `!restock` command remains an internal compatibility
route for ammo loading. Operators should test these rules on their own
bot if other custom filters or aliases are installed.

## Management, profiles and rankings

| Command | Function |
|---|---|
| `!duck start` | Enable automatic spawning (origin operator or owner). |
| `!duck stop` | Disable spawning (origin operator or owner). |
| `!duck spawn` | Force an encounter (origin operator or owner). |
| `!duck status` | Game state and current encounter. |
| `!duck stats [nick]` | Profile and statistics. |
| `!duck top` | All-time XP leaderboard. |
| `!duck weekly` | Weekly earned XP (UTC Monday start). |
| `!duck achievements [nick]` | Achievements. |
| `!duck collection [nick]` | Completed species encounters. |
| `!duck records [nick]` | Accuracy, fastest catch, streak, rarest and jams. |
| `!duck daily` | Today's challenge progress. |
| `!duck weather` | Current UTC phase and encounter weather. |
| `!duck level` | Level and progression. |
| `!duck help` | Short command reference. |

Append `--notice` to informational commands (where accepted) for private
notices. Game encounters and results are announced publicly on the designated
origin. Commands are case-insensitive and must be used in the destination
channel. Most commands use a three-second per-player cooldown; reloading
and cleaning require eight seconds. Cooldown repeats are silent.

## Shop and virtual economy

Coins buy gear and supplies; XP determines level and ranking. Spending coins
or receiving wildlife penalties cannot remove XP. Level 1 + floor(XP/1000).
At levels 5, 10, 15, 20 and 50 additional gear becomes available.

| Purchase key | Coins | Min level | Effect |
|---|---:|---:|---|
| standard | 6 / pack of 6 | 1 | Basic ammo |
| premium | 15 / pack of 6 | 5 | Arcade hit bonus |
| lucky | 25 / pack of 6 | 10 | Occasional extra coins |
| golden | 50 / pack of 6 | 20 | +25% catch XP |
| sights | 100 | 5 | Optic slot |
| scope | 250 | 10 | Improved optic slot |
| silencer | 300 | 15 | Barrel slot, less escape chance on a miss |
| choke | 200 | 15 | Barrel slot, arcade hit bonus |
| magazine | 350 | 15 | Capacity increases from 6 to 9 |
| cleaningkit | 50 | 1 | Restore condition to 100% |
| sunglasses | 75 | 1 | Eyewear slot |
| binoculars | 150 | 10 | New collection discovery XP |
| nightvision | 400 | 15 | Eyewear slot, night penalty reduction |
| camouflage | 250 | 15 | Chance to extend encounter after a miss |
| camera | 100 | 1 | Photo XP bonus |
| rescuekit | 100 | 1 | Rescue XP bonus |
| bread | 5 | 1 | Small consumable lure |
| crackers | 8 | 1 | Moderate consumable lure |
| premiumbait | 25 | 5 | Rare-encounter lure |
| duckcall | 100 | 1 | Reusable call |
| woodendecoy | 50 | 1 | Reusable lure |
| goldendecoy | 250 | 20 | Reusable rare lure |
| elitebadge | 1000 | 50 | Elite title and XP bonus |

A gear purchase **automatically equips** the item in its slot. Old gear is
retained in inventory and can be re-equipped. Purchased ammo is automatically
selected for the next reload; loaded rounds of a different type are returned
to their reserve before switching. Consumables are stored until used. Ammo
purchase quantities count six-round packs. Gear quantities must be one.
A profile with no loaded rounds, no reserve ammunition and fewer than six
coins can receive an emergency six-round pack once every 30 minutes using
`!reload`. Basic photography and rescues remain available without ammo.

Shot attempts have a small simulated jam probability that rises as condition
falls. Free `!clean` clears a jam and restores 20 condition; when you own a
cleaning kit, it consumes one and restores 100. `!use cleaningkit` specifically
requires a kit. Lures are used while waiting, one per next encounter per shared
scope, with a 90-second player cooldown. They reduce the waiting time by a
bounded amount and modestly increase rare encounter weights; they do not
create instant extra spawns or guarantee a catch. Lures are not consumed if
the next encounter already has a lure.

Daily challenges reset at UTC midnight. Completing them automatically grants
the bonus exactly once per challenge per day: 5 catches (+150 XP/20 coins),
3 photos (+100 XP/15 coins), 2 rescues (+150 XP/20 coins).
Collections count successful interactions with each species. Accuracy is
catches divided by catches + misses + wildlife penalties (not jams).
Fastest catch timer starts at encounter announcement enqueue time.

## Configuration and flood protection

Settings under `supybot.plugins.DuckMarsh`:

| Setting | Default |
|---|---|
| enabled | False |
| spawnMin | 600 seconds (10 minutes) |
| spawnMax | 3600 seconds (one hour) |
| encounterSeconds | 90 seconds |
| color | True |
| relayGroups | Empty |
| ignoreNicks | Common services and relay bots |

Timers: spawn min/max 15–3600 sec; encounter 20–120 sec. Previously saved
global or per-channel values override the new defaults. To explicitly set
the new timings on an existing installation, run as bot owner:

```irc
!config channel #duckhunt supybot.plugins.DuckMarsh.spawnMin 600
!config channel #duckhunt supybot.plugins.DuckMarsh.spawnMax 3600
!config channel #duckhunt supybot.plugins.DuckMarsh.encounterSeconds 90
!config supybot.protocols.irc.throttleTime 2.0
!flush
```

All output uses Limnoria's native ordinary outgoing message queue, including
IRC notices. No immediate-send bypass. The recommended two-second throttle
is bot-wide and applies on each connection. No fixed delay guarantees a
server will never disconnect the bot. Shop and inventory results include every item without pagination, packed
into bounded IRC lines; ordinary encounters and results use one bounded line
when possible. A busy external queue can reduce visible encounter time.

## Shared relays

Independent scopes by default. Explicitly link shared channels, with the
first endpoint as the only announcement origin:

```irc
!config supybot.plugins.DuckMarsh.relayGroups network1:#duckhunt,network2:#duckhunt
```

The bot must be joined to the origin and every peer where users play.
Enable the origin, and use [RelayGuard](../RelayGuard/) to filter mirrored chat/commands.
Configured service/relay nicks and common mirrored nick suffixes are ignored.
Separate scopes have separate player profiles. Stop before changing scopes;
changing the scope changes the leaderboard namespace. No automatic origin
failover is made. Console owner commands retain normal authorization.

## License

The application follows the repository's [MIT license](../LICENSE). All artwork, game rules and encounter names were created for DuckMarsh.

## Data, tests

Persistent SQLite file: `DuckMarsh.sqlite3` in the bot data directory.
Player identity is IRC-case-folded nickname plus network, not an authenticated
user identity. No private conversations, hostmasks or IP addresses are stored.
Profile state, inventory, equipped items, daily rewards and XP events are
saved together using a SQLite transaction. Encounters and per-command
cooldowns are in-memory.

```sh
PYTHONPATH=plugins python3 -m unittest DuckMarsh.test_core
supybot-test --no-network plugins/DuckMarsh
```
