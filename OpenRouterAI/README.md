# OpenRouterAI 1.2.2

Conversational AI for Limnoria using [OpenRouter](https://openrouter.ai/).
Python 3.10+; no additional Python packages. A valid OpenRouter API key is required.

## Install

Copy the OpenRouterAI directory into the bot's configured plugin directory.
Create a key at https://openrouter.ai/settings/keys and store it in
`openrouter-api.key` in the configured bot data directory (mode 600).
Never post credentials in IRC or include them in source distributions.
Load the plugin as the bot owner with `!load OpenRouterAI`.
Test with `!ai status` and `!ai Hello!`.

The default model is `openrouter/free`, which uses OpenRouter's automatic
free-model router. You may set `supybot.plugins.OpenRouterAI.model` to an
explicit `:free` model ID or an owner-configured `@preset/example-free`
preset that exists in your OpenRouter workspace. Use only free models in your preset and disable paid extras
such as paid web search, tools or other plugins. The request supplies zero
prompt/completion/request/image price ceilings through the documented provider
routing field. No application-side paid fallback or retry is attempted.
Provider behavior and quotas may change; use a no-spend key budget/guardrail
on OpenRouter where available. A reported nonzero completion cost pauses
generation, but is not a substitute for provider billing controls.

## Commands

| Command | Meaning |
|---|---|
| `!ai What is BGP?` | Question with conversation context |
| `!ai chat Hello` | Same conversational behavior as ordinary questions |
| `!ai once QUESTION` | One-shot question, no context used or stored |
| `!ai reset` | Remove the current conversation |
| `!ai explain IPv6` | Detailed explanation |
| `!ai code Explain Python list comprehensions` | Programming explanation (never executed) |
| `!ai models [PAGE]` | List available free text models, six per page, and last-used model |
| `!ai model [ID]` | Show or choose a listed free model for your current conversation |
| `!ai model default` | Return to the owner's configured preset |
| `!ai model openrouter/free` | Use OpenRouter's automatic free-model routing |
| `!ai length [short\|normal\|detailed\|default]` | Show or select a conversation's preferred reply length |
| `!ai short QUESTION` | One short answer without changing your length preference |
| `!ai normal QUESTION` | One normal-length answer |
| `!ai detailed QUESTION` | One detailed answer |
| `!ai status` | Authenticated OpenRouter key endpoint availability |
| `!ai usage` | Bot-process UTC daily attempts, answers, tokens and provider free quota when returned |
| `!ai help` | Command list |

Append `--notice` for a private IRC NOTICE. The original command is still
visible in the channel; send sensitive questions in a private message instead.
Do not send passwords, keys or sensitive personal data to the model.
Only explicitly submitted commands and enabled direct-address questions are sent to OpenRouter; no unrelated
IRC channel conversation is collected. The provider may process or retain
submitted prompts under its policies and selected model/provider policies.

Ordinary questions, `chat`, `explain`, and `code` maintain up to 12 previous turns by default (owner configurable up to 15) per IRC network, channel and
sender prefix, separate from private-NOTICE sessions, with a 30-minute
inactivity expiry and a 20,000-byte history cap. Oldest complete turns are removed
when the cap is exceeded. Conversations are memory-only, bounded to 128 sessions and
cleared on restart. Only final answer text is displayed and retained, never
provider reasoning. Model answers appear directly, without an OpenRouterAI Chat label. The default detailed mode requests about 10–12 meaningful lines; simple greetings may be shorter. Normal mode targets 4–7 lines, short mode 1–3 lines. Each mode has an output and completion-token cap, further constrained by the owner limits. The original model line breaks are preserved. Only displayed answer text is retained in conversation context.

## Natural conversation

The default personality is friendly, technical, and casual as appropriate for
the question, everywhere the plugin is used. Direct-address chat is opt-in per
channel. As bot owner, enable it in a channel with:

```text
!config channel #example supybot.reply.whenAddressedBy.nick True
!config channel #example supybot.plugins.OpenRouterAI.addressedChat True
```

Then an unknown command explicitly addressed to the bot, such as
`YourBot: What do you think about IPv6?` or `YourBot, how are you?`, may be
answered conversationally. This relies on Limnoria's nickname addressing being
enabled in that channel (`supybot.reply.whenAddressedBy.nick`). Explicit bot commands retain priority. Clearly phrased conversational questions (such as 'do you think…' or 'can you…') are routed to AI before command-name matching, preventing accidental invocation of unrelated commands. Unaddressed messages, known relay copies,
history batches and the bot's own messages are not submitted. Known relayed direct addresses are marked handled without sending a reply, even when direct chat is disabled on the receiving network, preventing duplicate unknown-command errors. This shares
conversation scope and rate limits with ordinary AI commands.

Free model selections and length preferences are memory-only and scoped to
the same IRC user/network/channel or private notice context. They reset on
restart. A live model catalog is cached for five minutes and filtered by
free variant ID, zero listed pricing and text output. No arbitrary paid
models or user-defined presets may be selected. Availability can change.

## Owner configuration

- `supybot.plugins.OpenRouterAI.model`: configured preset/free model.
- `supybot.plugins.OpenRouterAI.keyFile`: filename in bot data dir or absolute path.
- `supybot.plugins.OpenRouterAI.personality`: system prompt.
- `supybot.plugins.OpenRouterAI.dailyLimit`: 40 generation attempts per UTC day by
  default (bot-process local; resets on restart). Provider quotas remain
  enforced by OpenRouter.
- `supybot.plugins.OpenRouterAI.userCooldown`: 15 seconds.
- `supybot.plugins.OpenRouterAI.maxTokens`: 2048 completion tokens, including reasoning (64–4096).
- `supybot.plugins.OpenRouterAI.maxLines`: 12 lines per answer (4–15).
- `supybot.plugins.OpenRouterAI.memoryTurns`: 12 previous turns (1–15).
- `supybot.plugins.OpenRouterAI.defaultLength`: default per-channel length (detailed).
- `supybot.plugins.OpenRouterAI.addressedChat`: direct-address chat (default disabled).
- `supybot.plugins.OpenRouterAI.enabled`: per-channel switch (default enabled).
- `relayFilter`, `relayChannel`, `relayNetwork`, `relayNick`, `peerNetwork`,
  `peerNickSuffix`: optional incoming relay echo suppression. Disabled by
  default; configure the real network names, channel, relay nickname and
  relayed nick suffix before enabling. The external relay should allow public OpenRouterAI headings if desired, but never
  relay private notices.

One outstanding provider request at a time; at most 8 generation attempts per
minute. Requests are not retried automatically. Provider 429 observes cooldown;
401/403 pauses further provider requests until owner resolves access and
restarts/reloads plugin. Status uses /key and caches its result for 60 seconds.
If the provider does not return its daily free-model counter, local process
usage remains available.

Do not load two plugins that both provide the unqualified `ai` command unless
you are prepared to use the qualified command `!openrouterai ai QUESTION`.

## Relay configuration (optional)

For deployments with IRC relays, configure actual local network names and
the relay's source nickname and peer nick suffix. For example:

```text
!config supybot.plugins.OpenRouterAI.relayChannel #example
!config supybot.plugins.OpenRouterAI.relayNetwork network-a
!config supybot.plugins.OpenRouterAI.relayNick RelayBot
!config supybot.plugins.OpenRouterAI.peerNetwork network-b
!config supybot.plugins.OpenRouterAI.peerNickSuffix |network-a
!config supybot.plugins.OpenRouterAI.relayFilter True
```

Replace the illustrative values with your own relay configuration. Disable
this option on non-relayed installations (the default).

## Tests

From the plugin directory: `python3 -m unittest test_client test_adapter -v`
Offline tests use mock provider responses; live testing needs the configured key.
