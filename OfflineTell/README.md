# OfflineTell 1.0.0

Offline memos for Limnoria. Replace `BotNick` with your bot’s nickname and `!` with its command prefix. Requires Python 3, SQLite and Limnoria. No external services or extra Python packages.

## Using the bot

* `!tell Alex Your patch is ready` queues a NOTICE for Alex's next JOIN or ordinary message on this network. The command you enter in a channel is public.
* `/msg BotNick offlinetell tell Alex Your patch is ready` avoids posting the request in a channel. Use the actual bot nick if it differs.
* `!tellhere Alex Welcome back` delivers in the original channel, when Alex joins or speaks there. The channel may relay the message to other networks.
* `!untell 42` cancels pending memo 42. Use the same network and original nick!user@host. BotNick sends the number in its private acknowledgment.

Recipients are exact IRC nicknames with IRC case matching, not authenticated accounts. A new holder of a nick could get the memo. Do not use for secrets. Bot and server logs may retain content. The plugin never parses nicknames embedded in relay text. Use a network where BotNick sees the recipient directly.

The default expiry is 30 days. Limits are five pending per nick, five submissions per sender per minute, 20 pending per sender and 5,000 overall. Sender limits apply to the network and sender mask. Each memo can contain up to 240 UTF-8 bytes of printable text. SQLite stores pending bodies in plaintext in OfflineTell.sqlite3 under Limnoria's data directory with owner-only permissions. Expired items are pruned on load, new submissions and periodic activity. A successful enqueue removes the memo. IRC provides no read receipt, so a disconnect before transmission can lose it.

## Install and test

Use the same service account and Limnoria environment as BotNick. Check the plugin search path with `/msg BotNick config directories.plugins`. Start in an empty staging directory outside the bot's live working directory. Extract the archive there. Run the following from the directory containing OfflineTell with the matching virtual environment activated.

    limnoria-test --no-network --disable-multiprocessing --plugins-dir="$PWD" OfflineTell

Copy the extracted OfflineTell directory under one configured custom plugin directory. Stop if a folder with that name already exists. Leave the built-in Misc, Anonymous and Later plugins alone. From an authenticated owner account, record any current default for tell, then load OfflineTell.

    /msg BotNick owner defaultplugin tell
    /msg BotNick load OfflineTell
    /msg BotNick help offlinetell tell

Try `!offlinetell tell <nick> <message>` with a willing recipient. To route the unqualified !tell shortcut to this plugin, use

    /msg BotNick owner defaultplugin tell OfflineTell

The original commands remain available by plugin name, for example `!misc tell` or `!later tell` if loaded. OfflineTell does not import pending messages from other plugins. Check `/msg BotNick help tell` to confirm the selected command.

## Optional settings

    /msg BotNick config plugins.OfflineTell.onJoin False
    /msg BotNick config plugins.OfflineTell.expiryDays 14
    /msg BotNick config channel #example plugins.OfflineTell.allowPublic False

The first setting switches to delivery on speech only. Expiry changes apply to new memos. Disabling public delivery prevents new tellhere requests in that channel and sends previously queued public deliveries as notices instead.

## Rollback

Restore the previous default with `/msg BotNick owner defaultplugin tell PreviousPlugin`, substituting its actual name. If no explicit default existed, use `/msg BotNick owner defaultplugin --remove tell`. Then use `/msg BotNick unload OfflineTell`. Keep the database for pending messages if you plan to reload it.

## License

MIT. See the included LICENSE file.
