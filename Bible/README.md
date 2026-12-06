# Bible — Scripture and Biblical History for Limnoria

Version 1.0.0. A single command for Bible reading, phrase search, concordance,
translation comparison, biblical people, places, events, and literary context.
The bundled read-only SQLite database has 93,308 numbered verse records from the
KJV, archived WEB, and ASV source editions. All 66 books of the Protestant
collection are included in each translation. No API key, external dependency,
AI service, or runtime network call is required.

## Installation

Download the repository via GitHub **Code → Download ZIP**, or clone it,
then copy its `Bible/` folder into the bot's configured plugin directory.
The GitHub distribution contains the tested SQLite database in compressed
form to keep the download small. From the bot's working directory, run:

```sh
python3 plugins/Bible/prepare_data.py
ls -lh plugins/Bible/scripture.sqlite3
```

The setup helper expands the included gzip archive locally, verifies the
exact database checksum, SQLite integrity and all three record counts,
and does not download anything. It will not overwrite a different existing
database. If you received a standalone package already containing
`scripture.sqlite3`, preparation is not needed.

If the plugin is already installed, back up the old folder before replacing
it, and unload it first. No bot restart should be required. In IRC, as a bot
owner:

```irc
!load Bible
!bible status
!bible John 3:16
```

The package was tested with Limnoria 2026.10.4, using its actual IRC test
harness and the bundled database. It uses Python 3.10+ features and standard
library SQLite. If a bot already has a command named `bible`, use
`!Bible bible ...` or remove the conflict.

## Commands

| Command | What it does |
|---|---|
| `!bible help` | Command reference. |
| `!bible status` | Local database record counts and catalog sizes. |
| `!bible versions` | Installed versions; identifies the configured default. |
| `!bible sources` | Data and reference provenance. |
| `!bible John 3:16` | Read a verse using the configured translation. |
| `!bible John 3:16 WEB` | Read the same verse in WEB. |
| `!bible KJV John 3:16` | Translation prefix is also supported. |
| `!bible verse 1 Cor 13:4-7` | Read a range within one chapter. |
| `!bible Psalm 23` | Read a chapter, 3 verses per page. |
| `!bible chapter Romans 8 --page 2` | Read subsequent verses in a chapter. |
| `!bible compare John 1:1` | Compare KJV, WEB, and ASV; for a range, one verse per page. |
| `!bible search love` | Literal, case-insensitive substring or phrase match. |
| `!bible search good shepherd --version WEB --page 2` | Search a specific translation and page. |
| `!bible concordance faith --nt` | Whole-word/phrase matching; count matching verses, not word occurrences. |
| `!bible search peace --ot` | Restrict results to the Old Testament. |
| `!bible daily` | Deterministic verse of the UTC day from a curated reading list. |
| `!bible random [OT\|NT] [KJV\|WEB\|ASV]` | Random verse, optionally constrained by testament. |
| `!bible books [OT\|NT]` | Paginated canonical book list. |
| `!bible book Romans` | Book overview and chapter/verse-record statistics. |
| `!bible person Moses` | Biblical figure, with reading references. |
| `!bible people` | Browse the person catalog. |
| `!bible place Jerusalem` | Biblical place, with reading references. |
| `!bible places` | Browse the place catalog. |
| `!bible history` | Paginated biblical history timeline. |
| `!bible history Babylonian exile` | Event and date/context when supportable. |
| `!bible event Exodus` | Event entry and source passages. |
| `!bible dictionary covenant` | Short biblical term definition. |
| `!bible topic faith` | Curated thematic reading references. |
| `!bible topics` | Browse themes. |
| `!bible context Romans 8:28` | Book overview, available chapter note, and surrounding verses. |
| `!bible commentary Romans 8:28` | Original literary context notes where available, otherwise surrounding scripture. |

The historical catalog is intentionally curated rather than exhaustive: 46 people,
25 places, 18 events, 27 dictionary entries, 14 reading themes and short
overviews of all 66 books. Chapter-level commentary is limited to 15 curated
notes. Narrative descriptions are labeled as such, and dates are not invented
for disputed early traditions. The plugin does not claim to represent a
particular denomination's interpretation or to reproduce a complete
commentary or Strong's lexicon. English concordance is whole-word matching,
not a Hebrew/Greek lexicon.

Append `--notice` to return results to the requesting nick as private IRC
notices. Use `--page N` for more results, `--version WEB` for a specific edition,
and `--ot` or `--nt` for testament-scoped searches. Search terms should be 2–100
characters. Results are paginated and long verses split at word boundaries
into bounded UTF-8 IRC messages rather than truncating the verse.

## Daily announcements

Disabled on installation. The owner can enable a daily verse in a specific
network/channel using the bot's current connection. Times are UTC.

```irc
!bible daily on 14:00
!bible daily status
!bible daily off
```

From a private message to the bot on the destination network:

```irc
/msg <bot> bible daily on 14:00 #channel
/msg <bot> bible daily status #channel
/msg <bot> bible daily off #channel
```

The default time is 12:00 UTC. If enabled after the selected time, a verse may
be sent that day when the bot is connected and joined. Only an owner can
change or inspect these settings. State is stored atomically in the bot data
directory as `Bible-daily.json`; the UTC date is recorded before queueing a
message to avoid replay after restart. A failed send is not retried that day.
Only one announcement origin is maintained per case-folded channel name,
across all networks. For a relay using differently named channels, enable on
one side only. Existing RelayGuard input filtering applies unchanged; this
plugin adds no custom message listener or relay-specific bypass.

## Configuration

- `supybot.plugins.Bible.defaultVersion` — channel-specific default; KJV by default.
- `supybot.plugins.Bible.enabled` — channel-specific public command toggle;
  default true.
- `supybot.plugins.Bible.color` — global color/bold formatting, default true.

Set a translation default using Limnoria's Config plugin, e.g.
`!config supybot.plugins.Bible.defaultVersion WEB`. Never edit the bundled
database while the plugin is running. No automatic updates or external API
calls are performed.

## Tests

```sh
supybot-test --no-network plugins/Bible
PYTHONPATH=plugins python3 -m unittest Bible.test_core
```

See [SOURCES.md](SOURCES.md) for edition provenance, data notes, license
information, and references.
