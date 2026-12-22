# IRC NetworkEnforcer + AutoOper — 1.0.0

Two independent Limnoria plugins from the SystemHalt project. AutoOper performs
the IRC OPER login; NetworkEnforcer provides supervised moderation, audit,
policy and staff delegation. This consolidated release is intended for
Limnoria 2026.12.19 on Python 3.13 under a non-root user. No external Python
dependencies. Tested locally against simulated IRC callbacks, SQLite and policy
fixtures; the bundled configuration changes still need live acceptance testing.

## Features

- Automatic IRC OPER after SASL, on one configured TLS network.
- Raw IRC operator commands and Atheme service console, with restricted access.
- SQLite incident history, verified-account staff roles, whitelist and blacklist.
- Cross-channel message and repeat floods, join bursts, configured literal spam,
  and aggregate per-server connection notices. No clone detection or IP grouping.
- Conservative notice-evidence confirmation for KILL and AKILL LIST, with timeouts
  labeled unconfirmed. Other actions require operator-confirmed result until
  actual protocol evidence adapters are added.
- Per-channel monitor/enforce/ignore policies, emergency stop, reports.
- All automatic responses initially alert only; automatic KILL is an explicit
  opt-in only for reviewed accounts, with per-channel and global gates.
- Automatic KLINE/AKILL or permanent bans are not implemented.

## Installation and configuration

1. Install the directories AutoOper and NetworkEnforcer under the bot's configured
   plugins directory. Start the bot and load each using the owner:
   `%load AutoOper`, `%load NetworkEnforcer`. The percent prefix is an example.
   Both plugins have empty network settings and disabled authentication by default.
2. Configure SASL and TLS for the IRC network; enable certificate verification:
   `%config supybot.protocols.ssl.verifyCertificates True`
   and keep `%config supybot.log.level INFO` (never DEBUG with OPER credentials).
3. Set configurations privately via the bot's existing owner Config plugin:
   ```
   %config plugins.AutoOper.network example
   %config plugins.AutoOper.operName ModerationBot
   %config plugins.AutoOper.expectedNick ModerationBot
   %config plugins.AutoOper.credentialFile /absolute/private/path/.autooper-password
   %config plugins.AutoOper.alertChannel #enforcer
   %config plugins.NetworkEnforcer.network example
   %config plugins.NetworkEnforcer.ownerAccount owner-account
   %config plugins.NetworkEnforcer.operatorNick ModerationBot
   %config plugins.NetworkEnforcer.alertChannel #enforcer
   %config plugins.NetworkEnforcer.serverSuffix .example.invalid
   %config plugins.NetworkEnforcer.operservHost services.example.invalid
   %flush
   ```
   Replace every example. Obtain the exact OperServ host from WHOIS; leave blank
   if unknown. The server suffix must match trusted IRC server name suffixes;
   empty means server-notice monitoring is disabled. The operatorNick is the
   nickname in KILL notices, not necessarily the OPER account name.
4. Create the credential file using a secure local editor or password prompt.
   It contains the plain-text OPER password on one line, must be owned by the
   bot's Unix user, permissions 0600, and must not be a symlink. Do not put it
   inside a repository, transmit it via the IRC command console, or use a hashed
   IRCd password in the file. Require TLS in the IRCd operator block too.
5. Ensure the bot joins a private, staff-only alert channel and the desired
   monitored channels. Never relay sensitive security alerts to other networks.
6. Restart the bot and verify SASL, numeric 381, `%enforcer status`,
   `%enforcer policy show`, `%enforcer operator whoami`, and
   `%enforcer emergency status` before enabling enforcement.

The IRCd and services must independently authorize the bot's operator privileges;
the plugin does not grant IRC operator or services privileges itself. Direct KLINE
targets the connected IRC server unless explicitly routed; AKILL is the services
network-wide ban. Test syntax on the deployed IRCd version.

## Existing-preview migration

Stop only the bot service. Back up the two plugin directories, Limnoria config
and data/NetworkEnforcer.sqlite3 while stopped. Replace plugin source directories
with the bundle's versions, retaining the original configuration, credential
file and database. Add the settings listed above to the user's Limnoria config
before restarting, or initially start with both plugins disabled and set via the
owner Config plugin. The database file remains NetworkEnforcer.sqlite3 under the
configured Limnoria data directory; existing settings, records, lists and grants
remain in place. No database schema is dropped. Do not move or replace the OPER
credential file. The generic seed list for a new database contains common services
only; add trusted network-specific relay accounts/hostmasks explicitly. Existing
databases keep their original seeds.

The monitor/result/policy/delegation patch scripts are superseded by this package,
not dependencies. Do not apply them to the consolidated source.

## Security and limits

- Owner authorization requires the configured services account and Limnoria
  owner capability. Delegated roles require current verified services account
  via account-tag, or matching hostmask plus account-notify/extended-join state.
  No nickname-only authorization. Delegated users need not be IRCops themselves:
  owner grants explicitly delegate the bot's command permissions.
- Use the canonical `%enforcer ...` form; bare shortcuts may collide with other
  loaded plugins, especially Services and IRC owner commands.
- Commands are restricted to the designated network, enforcer channel or PM;
  elevated confirmation tokens bind to account and current hostmask for 60s.
  Advanced console is owner-only PM + confirmation; arbitrary passthrough is
  not whitelist-aware. Credential commands are deliberately blocked there.
- Staff accounts and whitelist entries receive protective treatment. Seeded nick
  entries are conservative exclusions, not proof of identity; use verified
  accounts/hostmasks where possible. Automatic KILL requires verified account,
  prior human-confirmed offense windows, fresh flooding evidence, no protection,
  active OPER, explicit response opt-in, enforce-enabled channel, global enforce,
  and rate limit. It is reset to monitor on restart/reconnect. No auto bans.
- Emergency stop persists in SQLite, blocks punitive dispatch, and resume returns
  to monitor. Manual advanced commands are powerful; account/system access must
  be tightly controlled. Never enable logging that records the OPER wire payload.
- Result confirmation is conservative and matches only known notice formats
  with unique correlated evidence. An unconfirmed record is not a failure.
  Queued commands may be rejected or delayed. No success inferred from a timeout.
- Connection notice monitoring counts server-level bursts without interpreting
  individual IPs; format and server notices depend on the deployed IRCd.
- SQLite may include hostmasks, operator IDs, and security events. Protect backups
  and staff channels. Retention cleanup is not automatic in this release.
- Report today is UTC day; weekly/monthly are rolling 7/30-day windows.
- No source includes live credentials, incident data or deployed configuration.

See [COMMANDS.md](COMMANDS.md) for the complete command reference,
[TESTING.md](TESTING.md) for acceptance checks, and [AutoOper](../AutoOper/)
for standalone authentication setup. Both plugins use the [MIT license](LICENSE).
