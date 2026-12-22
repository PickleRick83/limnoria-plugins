# NetworkEnforcer command reference

Use the configured Limnoria prefix; examples use `%`. Canonical syntax
`%enforcer <command>` avoids conflicts. Commands work only on the configured
network in the private staff channel or PM; advanced consoles and confirmations
are PM-only. Role checks apply at both request and confirmation time.

## Status and reports

| Command | Purpose |
|---|---|
| `%enforcer help` | Command list |
| `%enforcer status` | Version, mode, oper status, lists, alerts |
| `%enforcer stats` | Count incidents by category |
| `%enforcer incidents` | Five latest incident records |
| `%enforcer history <nick>` | Five latest records for nickname |
| `%enforcer results [offset]` | Action outcomes (8 per page) |
| `%enforcer result <id>` | Outcome and linked evidence IDs |
| `%enforcer report today\|weekly\|monthly` | UTC today / rolling 7d / rolling 30d |
| `%enforcer database status` | File size, incident count, review count |
| `%enforcer offenders [offset]` | Confirmed offender windows |
| `%enforcer topoffenders [offset]` | Same offender report |
| `%enforcer action result <id> success\|failed` | Operator-confirmed unresolved result |

## Manual enforcement

| Command | Purpose |
|---|---|
| `%enforcer kill <nick> <reason>` | IRC KILL |
| `%enforcer kline <user@host> <minutes> <reason>` | Temporary KLINE; 1–10080 minutes |
| `%enforcer unkline <mask>` | Remove KLINE |
| `%enforcer akill <nick\|user@host> <duration> <reason>` | Temporary services AKILL; e.g. 60, 1h, 1d |
| `%enforcer unakill <mask\|entry-number>` | Remove AKILL |
| `%enforcer akilllist` | Query services AKILL list |
| `%enforcer xline <pattern> <reason>` | Owner IRC XLINE |
| `%enforcer resv <nick\|channel> <reason>` | Owner IRC RESV |
| `%enforcer forcejoin <nick> <channel>` | Owner IRC FORCEJOIN |
| `%enforcer forcepart <nick> <channel>` | Owner IRC FORCEPART; availability depends on IRCd |
| `%enforcer wallops <message>` | Owner IRC WALLOPS |
| `%enforcer global <message>` | Owner services GLOBAL |
| `%enforcer confirm <token>` | Confirm exact pending change in PM within 60s |

KLINE / AKILL additions, removals and high-impact commands require confirmation.
Ordinary KILL rejects protected targets. Direct shortcuts use narrow masks; advanced
console is separate. Delegates can apply temporary bans up to seven days.
The operator block and services must permit each command. Some IRCds use different
commands (e.g. forced part); an unsupported action may remain unconfirmed.

## Advanced, owner-only

| Command | Purpose |
|---|---|
| `%enforcer ircd <command> [args]` | Confirmed raw IRC command; use space-colon before trailing parameter |
| `%enforcer operserv <command> [args]` | Confirmed OperServ message |
| `%enforcer nickserv <command> [args]` | Confirmed NickServ message |
| `%enforcer chanserv <command> [args]` | Confirmed ChanServ message |

Advanced paths do not apply whitelist mask checking. Do not enter credentials;
credential/relay commands such as OPER, PASS, AUTHENTICATE, PRIVMSG, NOTICE,
IDENTIFY and REGISTER are refused. Detailed raw arguments are not written to
incident records. Command result forwarding is not general-purpose; inspect
operator/server notices where necessary.

## Lists and spam rules

| Command | Purpose |
|---|---|
| `%enforcer whitelist list [offset]` | View protected identities (8 per page) |
| `%enforcer whitelist add <type:value> [reason]` | Add protection |
| `%enforcer whitelist remove <type:value>` | Remove protection |
| `%enforcer whitelist check <type:value>` | Check exact list entry |
| `%enforcer blacklist list [offset]` | View blacklisted identities |
| `%enforcer blacklist add <type:value> [reason]` | Add alert-only blacklist |
| `%enforcer blacklist remove <type:value>` | Remove blacklist entry |
| `%enforcer blacklist check <type:value>` | Check exact entry |
| `%enforcer spam list` | List literal spam phrases |
| `%enforcer spam add <phrase>` | Add literal case-insensitive text (4–120 chars) |
| `%enforcer spam remove <phrase>` | Remove literal text |

Identity types: account, nick, host, mask. Prefer authenticated account or
verified hostmask, not nickname alone. Existing seeds are conservative exemptions.
Manual list entries do not expire; automatic review-blacklist entries expire.

## Review and monitoring policy

| Command | Purpose |
|---|---|
| `%enforcer review list [offset]` | View pending incident review IDs |
| `%enforcer review confirm <id>` | Confirm violation, may update temporary blacklist |
| `%enforcer review dismiss <id>` | Dismiss false positive |
| `%enforcer policy list` | Show detection thresholds |
| `%enforcer policy set <key> <number>` | Adjust threshold |
| `%enforcer policy show` | Show response actions |
| `%enforcer policy <category> <action>` | Set response action |
| `%enforcer mode monitor\|paused\|enforce` | Global operating mode |
| `%enforcer channel #channel [monitor\|ignore\|enforce]` | Channel policy |
| `%enforcer channels [offset]` | Explicit channel policies |
| `%enforcer emergency status` | Is stop latched? |
| `%enforcer emergency stop` | Persistent enforcement stop |
| `%enforcer emergency resume` | Clear stop; remain monitor |

Defaults: cross_messages=12 in 5s; cross_repeat=5 in 12s;
connect_burst=20 per server in 10s; confirmed_threshold=3 distinct reviewed
minute windows; review_window_days=7; blacklist_minutes=1440.
A single hostmask/channel triggers message flood at 10/5s or repeat at 5/12s.
Two or more distinct channels are needed for cross-channel detection.
Connection format is IRCd-specific, and no IP grouping or clone scoring exists.

Response categories: flood, repeat, cross, spam, join, connection.
All default to alert; warn is available except for connection. Kill is supported
only for flood/repeat and requires explicit owner opt-in and prior reviewed
violations from a verified account. Enforce requires global and channel opt-in.
Automatic actions are capped at three warnings per minute and two KILLs per
ten minutes, plus the common operator dispatch rate limit. No auto KLINE/AKILL.

## Staff roles

| Command | Purpose |
|---|---|
| `%enforcer operator whoami` | Show current authenticated role |
| `%enforcer operator list [offset]` | Owner list delegated accounts |
| `%enforcer operator info account:<name>` | Owner inspect role |
| `%enforcer operator add account:<name> observer\|operator\|administrator` | Owner grant/change role; PM confirmation |
| `%enforcer operator remove account:<name>` | Owner revoke role; PM confirmation |

Observer: reports/history/lists/status and AKILL list query.
Operator: observer plus temporary manual KILL/KLINE/AKILL, narrow removal,
review and result recording, emergency stop.
Administrator: operator plus list changes, alert/warn policies, selected numeric
settings, monitor/ignore channels, monitor/paused mode and emergency resume.
Owner: all above plus advanced console, grants, automatic KILL arming,
enforce mode and enforce-enabled channels. Staff accounts are protected.

## Direct shortcuts

`%operstatus`, `%kill`, `%kline`, `%unkline`, `%akill`, `%unakill`,
`%akilllist`, `%xline`, `%resv`, `%forcejoin`, `%forcepart`, `%wallops`,
`%global`, `%ircd`, `%operserv`, `%nickserv`, `%chanserv`.
Use `%enforcer` if another installed plugin owns a shortcut.
