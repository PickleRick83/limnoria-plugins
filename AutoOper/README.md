# AutoOper — 1.0.0

Automatically sends the IRC OPER command after successful SASL registration on one configured TLS network. Intended for Limnoria 2026.12.19 and Python 3.13. No external dependencies. This public build has offline mock tests; validate with your IRCd before production use.

## Setup

Copy this directory into your configured Limnoria plugins directory. As bot owner, load `!load AutoOper` and configure it privately (adjust the prefix and all examples):

```text
!config supybot.protocols.ssl.verifyCertificates True
!config supybot.log.level INFO
!config plugins.AutoOper.network example
!config plugins.AutoOper.operName ModerationBot
!config plugins.AutoOper.expectedNick ModerationBot
!config plugins.AutoOper.credentialFile /absolute/private/path/.autooper-password
!config plugins.AutoOper.alertChannel #enforcer
!flush
```

Enable TLS and SASL on the selected network and require TLS in the IRCd operator block. Create the password file privately on the bot host, owned by the bot service user with permissions 0600; the file contains a single plaintext OPER password, not the IRCd's password hash. Do not use a symlink or commit the file. Never send the password through IRC configuration commands or enable wire/debug logging.

Restart the bot. Confirm SASL success and numeric 381 in the IRCd/bot logs, and optionally the success notification in the configured private staff channel. AutoOper attempts authentication once per registration, refuses nonmatching nicknames or incomplete configuration, and does not grant privileges itself. The IRCd must already authorize the operator account.

Leave the network setting blank to disable the plugin. Changes to the plugin's settings require a restart or reload; OPER is attempted on the next registration.

See [NetworkEnforcer](../NetworkEnforcer/) for the companion supervised network moderation plugin and [acceptance tests](../NetworkEnforcer/TESTING.md). Licensed under the [MIT license](LICENSE).
