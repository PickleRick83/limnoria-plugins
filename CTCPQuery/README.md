# CTCPQuery

CTCPQuery is a Limnoria plugin that sends direct CTCP queries to individual
IRC nicknames.

## Commands

- `!version <nick>` — request the target's CTCP VERSION response.
- `!ping <nick>` — measure the round-trip time of a CTCP PING request.

Responses use the following formats:

- `[version] nick :: client version string`
- `[ping] nick :: N ms`

If no matching response arrives within 10 seconds:

`No CTCP response was received.`

## Behavior

- Requests are sent directly to the specified nickname.
- The bot's own nickname and invalid nicknames are rejected.
- Duplicate pending VERSION requests to the same nickname on the same
  connection are prevented.
- PING requests use unique tokens to match replies.
- Unsolicited, malformed, misaddressed, and unrelated replies are ignored.
- Remote VERSION text is sanitized and limited in length.
- Pending timeout events are cancelled when a response arrives or the
  plugin is unloaded.

## Installation

Place the `CTCPQuery` directory in the Limnoria plugins directory, then load
it using the normal Limnoria plugin-loading procedure.

To make `!ping` and `!version` resolve to this plugin by default, configure
the corresponding `supybot.commands.defaultPlugins` entries. This routing
change is optional and is not performed by this plugin.
