# RelayGuard 1.0.0

A universal incoming IRC relay-copy filter for Limnoria. It uses Limnoria's
`inFilter` hook to stop processing duplicate incoming channel PRIVMSGs
before normal plugin callbacks, so command plugins, URL previews,
direct-address chat and other message-driven plugins share one rule.
No edits to individual plugins or the relay service are needed.

Python 3.10+; no additional dependencies or API keys.

## Installation

Copy the RelayGuard directory into the bot's configured plugin directory.
As the bot owner, load `!load RelayGuard`.

The public edition is disabled by default and has no preconfigured
network names, channels, relay nickname or mirrored nickname suffix.

## Configuration

The example assumes the same Limnoria process connects to two networks:
`network-a`, where a relay client named `RelayBot` forwards messages from
`network-b`, and `network-b`, where mirrored users from `network-a` have
a nickname suffix of `|network-a`. Both connections are joined to the
same linked channels. Replace every example with your actual values.

```irc
!config supybot.plugins.RelayGuard.relayNetwork network-a
!config supybot.plugins.RelayGuard.relayNick RelayBot
!config supybot.plugins.RelayGuard.peerNetwork network-b
!config supybot.plugins.RelayGuard.peerNickSuffix |network-a
!config supybot.plugins.RelayGuard.channels #general,#chat
!config supybot.plugins.RelayGuard.enabled True
```

Use the bot's internal Limnoria network identifiers, not relay service
network labels unless they are identical. The channels setting accepts
comma- or whitespace-separated names. Use explicit names for channels
that are actually linked with matching names. An optional `*` matches
all shared channel names; do not use this when same-named channels on two
networks are unrelated.

Check configuration privately as the bot owner:
```irc
/msg YourBot relayguard status
```

## Commands

| Command | Description |
|---|---|
| `!relayguard status` | Configuration and aggregate counters, private reply |
| `!relayguard reset` | Reset aggregate counters, private reply |

Both commands require the Limnoria owner capability. Counters are
process-local, memory-only, and never include message content, URLs,
passwords or personal data.

Disable immediately with:
```irc
!config supybot.plugins.RelayGuard.enabled False
```

## Behavior and limitations

Only channel PRIVMSGs on selected channels are considered. An incoming
message from the relay client's nickname on the first network, or a
mirrored user bearing the configured suffix on the second network, is
suppressed when the other connection in the same bot process is connected
and its bot is joined to the corresponding channel. Otherwise the filter
leaves the message alone. This is a presence check, not a guarantee that
another plugin is enabled or that the original message arrived.

Private messages, NOTICE, JOIN, PART, QUIT, MODE, and numerics pass
through. RelayGuard does not change user-to-user IRC relay communication.
Limnoria updates IRC state before inFilter but suppressed channel
messages do not reach normal plugin callbacks, including logging, Seen,
keyword/trigger, and other non-command plugins. The original local copy
normally reaches plugins. Only enable filtering on paired channels
where the same bot is intended to serve both networks. Disable filtering
for channels where remote-message logging or triggers are required
independently.

Matching is based on configurable nickname conventions, not authenticated
identity. This is a duplicate-suppression helper, not an authorization
or security boundary. It is intended for the specified clientbot and
mirrored-nickname topology, not arbitrary relay protocols, different
channel mappings, or separate bot processes. Existing per-plugin relay
rules are not automatically overridden or removed.

Test both directions, including local commands, URL previews and private
commands. No relay service restart is needed.

## Tests

Run `python3 -m unittest test_relayguard -v` from the plugin directory.
Offline tests exercise both directions, local traffic, messages on
unrelated channels, private messages, events, missing origin connections,
disabled filtering and aggregate counters.
