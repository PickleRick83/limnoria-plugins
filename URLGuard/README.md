# URLGuard

URLGuard automatically shows page titles for links posted in IRC channels. It can check the linked domain against Quad9’s threat-blocking resolver. The page title uses plain text. The full domain-check status is bold, and its bracketed tag is colored. The `9` in `quad9` is red, and `check` is italic.

| Tag | Color | Meaning |
| --- | --- | --- |
| `[Verified] quad9 check` | Green | Quad9 returned a successful domain lookup without a block. |
| `[Listed BAD] quad9 check` | Red | Quad9 returned a block for the original domain or a redirect destination. |
| `[Unavailable] quad9 check` | Orange | A domain check could not be completed. |

A typical reply is `Example Domain | [Verified] quad9 check`. Quad9 checks the hostname. The green tag indicates the outcome of that domain lookup. URLGuard still displays a title when it can retrieve one.

## Install

1. Copy the `URLGuard/` folder into a configured Limnoria plugin directory. Use `!config supybot.directories.plugins` to find the available directories.
2. Install `requests` and `beautifulsoup4` in the Python environment that runs Limnoria. For Quad9 checks, ensure `/usr/bin/curl --version` lists `HTTP2` in its features and the bot can reach `dns.quad9.net` over HTTPS.
3. If upgrading from URLtitle, unload that plugin first to avoid duplicate previews. As the bot owner, load URLGuard and enable title previews and domain checks in a channel.

```text
!load URLGuard
!config channel #example supybot.plugins.URLtitle.enabled True
!config channel #example supybot.plugins.URLGuard.safeBrowsing True
```

URLGuard reads the existing `URLtitle` settings for title previews. The setting named `safeBrowsing` enables Quad9 checks. Quad9 receives the hostname, and its public resolver needs no API key.

To make Quad9 the default for every channel with title previews enabled, set the global value. Network and channel overrides still apply.

```text
!config supybot.plugins.URLGuard.safeBrowsing True
!flush
```

Post `https://example.org/` in an enabled channel to test. A posted link triggers the preview automatically.

## Attribution

URLGuard includes URLtitle code by Barry Suridge, redistributed with permission. Original copyright notices are retained. See the [upstream project](https://github.com/Alcheri/URLtitle) and the [Quad9 service documentation](https://docs.quad9.net/services/).
