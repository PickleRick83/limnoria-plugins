# BatchedRSS

Queue RSS and Atom headlines for paced IRC announcements. Based on Limnoria’s built-in RSS plugin, with the batching, feed health reporting, and delivery tracking developed for SystemHalt’s clu bot.

## Install

Copy the `BatchedRSS` folder into a configured Limnoria plugin directory. Install `feedparser` in the same Python environment as Limnoria, for example with `python -m pip install feedparser` in your virtualenv or `pipx inject limnoria feedparser`. Then run `!load BatchedRSS` as the bot owner. Replace `!` with your bot’s prefix.

BatchedRSS uses its own configuration and data files. It can run alongside built-in RSS. Use `!batchedrss` for this plugin, and subscribe each feed in only one plugin if you want a single set of announcements.

## Commands

| Command | What it does |
| --- | --- |
| `!batchedrss addfeed limnoria TECHNOLOGY https://github.com/ProgVal/Limnoria/tags.atom` | Register and subscribe to a feed in the current channel. Requires channel operator capability. |
| `!batchedrss feedlist` | List subscriptions in the current channel. |
| `!batchedrss limnoria 3` | Request up to three headlines immediately. |
| `!batchedrss health limnoria` | Show the status of a feed. Omit its name to list all statuses. |
| `!batchedrss removefeed limnoria` | Unsubscribe from the feed in the current channel. The bot owner can add `all` to remove the registration and subscriptions across joined channels. |
| `!batchedrss forceupdate` | Fetch subscribed feeds immediately and queue headlines for scheduled delivery. Bot owner only, with a five-minute cooldown. |

Use underscores in categories that contain spaces, such as `WORLD_NEWS`.

## Scheduling and settings

By default, each cycle takes 16 minutes. BatchedRSS starts refreshing subscribed feeds two minutes before publication, then delivers at most one queued headline per channel every three seconds during the first eight minutes of the next cycle. It queues up to five headlines per feed and channel, preferring unseen headlines before rotating through older items. The pending queue is saved in the bot’s data directory and retained for retries after an IRC 404 rejection.

To restrict announcements to one or more networks, set `supybot.plugins.BatchedRSS.announceNetworks` as the bot owner. Use the network names configured in Limnoria. An empty list allows subscribed channels on any network.

```text
!config supybot.plugins.BatchedRSS.announceNetworks DALnet
!config supybot.plugins.BatchedRSS.waitPeriod 960
!config channel #news supybot.plugins.BatchedRSS.maximumAnnounceHeadlines 3
```

`waitPeriod` sets the batch interval in seconds, with a minimum of 180 seconds for scheduling. For shorter intervals, the send window is at most half the cycle. To move an existing RSS installation to BatchedRSS, recreate its subscriptions under `supybot.plugins.BatchedRSS`.

## License

[BSD 3-Clause](LICENSE), with upstream copyright notices preserved.
