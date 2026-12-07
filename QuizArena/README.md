# QuizArena 1.1.0

An original, category-based competitive trivia game for Limnoria IRC bots.
10,000 bundled questions in 25 categories, each with two progressive
hints (20,000 total). Five difficulty levels. No API key, network service, third-party
question feed, or additional Python package required.

## Install

Download the repository via GitHub **Code → Download ZIP**, or clone it.
Copy its `QuizArena/` directory, including `questions.txt`, into the bot's
configured plugin directory. The standalone release archive, if used instead,
can be extracted directly into the bot's working directory.

For upgrades, back up the previous plugin folder and bot data first, then
unload the old plugin while no game is active and replace the folder.
In IRC, as a bot owner:

```irc
!load QuizArena
!quiz bank
!quiz help
```

## Play

```irc
!quiz start
!quiz start astronomy
!quiz start lightning 5
```

A classic game has a 30-second lobby followed by ten questions, each with
a 45-second deadline and a 10-second intermission. The person starting the
game is enrolled automatically. In open game modes, no registration or
`join` command is required; a user who answers correctly is enrolled.
**Just type the answer into the channel.** There is no answer trigger.

Example:

```text
<bot> QuizArena QUESTION | Round 3/10 | Astronomy | 300 points | 45s
<bot> QuizArena QUESTION | Which planet is home to Olympus Mons?
<Ben> Jupiter
<bot> QuizArena HINT | 1/2 | It is known for its reddish appearance. | 225 points remaining
<Rick> mars
<bot> QuizArena CORRECT | Rick answered Mars and earned 225 points!
<bot> QuizArena SCORE | Rick: 225 | Ben: 0
<bot> QuizArena GAME | Next question in 10 seconds.
```

(Players appear in standings once enrolled, whether through starting/joining
or by answering correctly.) The plugin uses actual IRC bold and color codes.
There are no emoji dependencies.

Answers are exact after normalization: case, unnecessary whitespace,
common punctuation, and accents are ignored. Explicit aliases are accepted
where provided. Meaningful characters such as digits, decimal points, plus
and hash signs are preserved; there is no fuzzy matching or automatic spelling
guessing. A wrong guess produces no reply or penalty. Because normal chat
cannot reliably be distinguished from an incorrect guess, only correct
answers are recorded, not the text or number of unrelated chat messages.

### Hints and points

Difficulty 1–5 is worth 100–500 points. The first hint reduces the base point
value to 75%; the second reduces it to 50%. By default, hints appear at 15
and 30 seconds. For different round durations they appear at one-third and
two-thirds of the time. Players can request a manual hint using
`!quiz hint`; the first has a minimum delay and the second is separated from
the first by a short cooldown. Hints are public and both automatic and
manual hints are independently configurable. Optional speed and streak
bonuses are disabled by default.

Each round ends on the first accepted answer or at the deadline. Scoring
and timer operations use a single lock and a monotonic clock, so two answers
cannot both win the same round.

## Game modes

| Mode | Example | Rules |
|---|---|---|
| Classic | `!quiz start classic 10` | Mixed categories and difficulties; open participation. |
| Category | `!quiz start music` | Use one subject; e.g. `!quiz start category world history 5`. |
| Difficulty | `!quiz start hard 5` | Beginner, easy, intermediate, hard or expert; expert mixes levels 4 and 5. |
| Lightning | `!quiz start lightning 5` | At most 20 seconds per question and 5-second intermissions. |
| Solo | `!quiz start solo 5` | Only the starter may answer. |
| Teams | `!quiz start teams` | Red and blue teams; choose during the lobby with `!quiz team red` or `!quiz team blue`. Both teams must enter. Scores are pooled. |
| Survival | `!quiz start survival 10` | Join in lobby, minimum two players. Three lives each; a missed round costs one life. A correct answer protects the winner. Ends at one survivor or the round limit. |
| Daily | `!quiz daily` | One question per game scope per UTC date; open participation. |

Round count 1–25, subject to available distinct questions. An explicit count
larger than the matching bank is rejected. Category/difficulty filters
may use fewer rounds when the default count exceeds their bank. The last
100 asked question IDs are remembered per game scope; older questions are
reused when the eligible pool is exhausted. No repeated prompt within a game.

## Commands

| Command | Description |
|---|---|
| `!quiz help` | Command overview. |
| `!quiz start [mode/category] [rounds]` | Start a game in the current channel. |
| `!quiz join` | Optional enrollment; required in the survival lobby. |
| `!quiz leave` | Withdraw. Already earned points remain. |
| `!quiz team red` / `!quiz team blue` | Choose a team during a team-game lobby. |
| `!quiz hint` | Request the next available public hint. |
| `!quiz skip` | Vote to skip; requires a majority of active enrolled players. |
| `!quiz question` | Show the current question, remaining points and time. |
| `!quiz score` | Current scores or team totals. |
| `!quiz stop` | Starter, channel operator or bot owner can stop a game. |
| `!quiz status` | Active mode/phase and designated relay origin. |
| `!quiz categories` | All categories and question counts. |
| `!quiz bank` | Number of bundled and custom questions. |
| `!quiz leaderboard [page]` | All-time leaderboard for this game scope. |
| `!quiz weekly [page]` | Leaderboard for the current UTC week (Monday start). |
| `!quiz monthly [page]` | Current UTC calendar month. |
| `!quiz stats [nick]` | Completed games, wins, points, correct answers, streaks, best category. |
| `!quiz achievements [nick]` | Milestones earned. |
| `!quiz daily` | Start today's single-question challenge. |
| `!quiz daily on [HH:MM]` | Owner only; enable automatic daily game at UTC time. |
| `!quiz daily off` | Owner only; disable schedule. |
| `!quiz daily status` | Owner only; inspect schedule. |

For stats in shared games use `network:nick` to select a player on another
network. Append `--notice` to informational commands for private IRC NOTICE
output. Game announcements, hints, scores after rounds and winners are public.

Data is saved to `QuizArena.sqlite3` in Limnoria's data directory. Player
identity is network + IRC-case-folded nickname; this is a nickname-based
game leaderboard, not an account-authenticated system. Statistics include
only completed games; an interrupted or stopped game is not added to ranks.
No raw chat, hostmasks, IP addresses or incorrect chat messages are stored.
Active games do not resume after reload/restart.

## Question categories

General Knowledge, World History, Science, Geography, Computers and
Technology, Mathematics, Music, Movies and Television, Literature,
Biblical Knowledge, Ancient Civilizations, Astronomy, Engineering, Sports,
Politics and Government, Military History, Animals and Nature, Food and Drink,
Art and Humanities, Brain Teasers, Famous People, Hobbies and Games, Religion
and Philosophy, Video Games, World Cultures.

Version 1.1.0 preserves the original 180 questions and expands the offline bank
with 9,820 adapted questions from the openly licensed OpenTriviaQA dataset.
The added questions were screened for standalone typed answers and duplicate
prompts; difficulty estimates and progressive word/letter-pattern hints were
generated during conversion. The source is community-contributed, so some
answers may be imperfect; the bank was structurally validated but not
individually fact-checked. See [QUESTION-SOURCES.md](QUESTION-SOURCES.md) for
attribution, data licensing, and category counts. The game is not affiliated
with any quiz show.

Upgrading replaces only the plugin files. Keep the existing
`QuizArena.sqlite3` data file to preserve player statistics, custom questions,
and the recent-question history. All original question IDs remain unchanged.

### Add your own question

Bot owners can add and remove custom questions through private messages
(the answer is visible in a channel if you type it there):

```irc
/msg YourBot quiz add Mathematics | 2 | What is 12 times 12? | 144 | It is a perfect square. | It is twelve dozen. | one hundred forty four
/msg YourBot quiz remove u-<ID returned by add>
```

Difficulty 1–5. Two hints required. Alternative answers are optional,
separated with semicolons. Duplicate prompts are rejected. Custom questions
are stored in the database; removing one does not alter a game already in
progress. New categories are allowed. The question data is also editable
in the bundled `questions.txt` format while the plugin is unloaded.

## Configuration

All game settings below are channel-aware via Limnoria's Config plugin.
Use the actual destination channel on the network where the bot is connected.

| Variable under supybot.plugins.QuizArena | Default |
|---|---|
| enabled | True |
| rounds | 10 |
| questionSeconds | 45 |
| lobbySeconds | 30 |
| breakSeconds | 10 |
| autoHints | True |
| manualHints | True |
| speedBonus | False |
| streakBonus | False |
| publicStart | True |
| autoDaily | False |
| dailyTime | 14:00 (UTC) |
| color (global) | True |
| relayGroups (global) | Empty |
| ignoreNicks (global) | Common services and relay bot nicks |

Valid timer ranges: question 15–120 seconds, lobby 5–60, intermission
3–30 (values clamped). Automatic games are disabled by default. Owners may
enable scheduled daily games from the destination channel, or privately
append the channel name, e.g. `/msg YourBot quiz daily on 14:00 #example`.
Once a day's challenge is started the UTC date is claimed persistently;
there is no second daily challenge after a restart. If a scheduled channel
becomes available later that day, the game can start at that time. The daily
schedule is checked every 30 seconds and only starts while the origin is
connected, joined, enabled and idle.

### RelayGuard / shared multiplayer

Independent games are the default. To explicitly join two or more
relayed network/channel endpoints into one shared game, configure
`relayGroups` as a global value. The **first endpoint** is the only public
announcement origin for the group:

```irc
!config supybot.plugins.QuizArena.relayGroups network1:#example,network2:#example
```

A second independent group can be added with a semicolon between groups.
Use actual Limnoria network configuration names. Leave the value empty to
keep all games independent. Configure routes only while idle; changing
scope changes the leaderboard namespace. The bot must be connected and
joined to the announcement origin and each participating peer to receive
their direct input. The relay itself carries one announcement to the other
side; no duplicate broadcast is generated by the plugin.

Use [RelayGuard](../RelayGuard/) to filter mirrored inputs on the participating channels.
QuizArena additionally ignores configured relay/service nicks and mirrored
`nick|network` suffixes for members of a shared group. Customize
`ignoreNicks` for the actual relay bots. A relay's nonstandard nickname
rewriting should be tested before a shared game goes live. The origin is
not automatically switched on disconnect, avoiding duplicate output.

## IRC flood protection

All QuizArena announcements and ordinary command replies use Limnoria's
normal outgoing message queue. Set the bot's native message throttle as
an owner before playing on flood-sensitive networks:

```irc
!config supybot.protocols.irc.throttleTime 2.0
!flush
```

This sets a minimum two-second interval between ordinary queued messages
on each connection, including output from other plugins. It is a bot-wide
setting, not a QuizArena-only setting. Immediate protocol messages can bypass
the queue; the setting reduces flood risk but cannot guarantee that a server
will never disconnect a bot. A busy queue can delay the delivery of a clue
or score relative to the game's internal timer; consider longer round and
intermission times on busy networks. Do not set the throttle to zero on
production networks. QuizArena does not sleep in its game-processing thread.

## License

The application code follows the repository's [MIT license](../LICENSE).
The 9,820 adapted OpenTriviaQA questions are separately licensed under
CC BY-SA 4.0. See [QUESTION-SOURCES.md](QUESTION-SOURCES.md) for attribution,
license links, and category counts.

## Testing

Tested on Limnoria 2026.10.4, including direct unprefixed IRC answers, case
normalization, deadline/hint scoring, persistent rankings, color formatting,
and a simulated two-network shared game.

```sh
supybot-test --no-network plugins/QuizArena
PYTHONPATH=plugins python3 -m unittest QuizArena.test_core
```
