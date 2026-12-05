"""Limnoria IRC adapter: explicit commands and optional direct-address chat."""
from pathlib import Path
from supybot import callbacks, conf, ircmsgs, ircutils
from supybot.commands import wrap, optional
from .client import (AIError, OpenRouter, Service, generation_prompt, relayed, scope,
                     validate_model, addressed_prompt, conversational_question, LENGTHS)

class OpenRouterAI(callbacks.Plugin):
    """Technical and casual conversational AI via OpenRouter."""
    threaded = True
    # Handle direct-address questions before the stock unknown-command reply.
    callBefore = ["Dunno"]

    def __init__(self, irc):
        super().__init__(irc)
        self.service = Service()

    def _reply(self, irc, msg, notice, title, body):
        text = body if title == "Chat" else ircutils.bold(ircutils.mircColor("OpenRouterAI " + title, "blue")) + " | " + body
        if notice:
            irc.queueMsg(ircmsgs.notice(msg.nick, text))
        else:
            irc.reply(text, prefixNick=False)

    def _client(self):
        path = Path(self.registryValue("keyFile"))
        if not path.is_absolute():
            path = Path(conf.supybot.directories.data()) / path
        return OpenRouter(path)

    def _relay_echo(self, irc, msg):
        return self.registryValue("relayFilter") and relayed(
            msg.channel, irc.network, msg.nick,
            *[self.registryValue(k) for k in ("relayChannel", "relayNetwork", "relayNick", "peerNetwork", "peerNickSuffix")])

    def _enabled(self, irc, msg):
        return not msg.channel or self.registryValue("enabled", msg.channel, irc.network)

    def _default_length(self, irc, msg):
        value = self.registryValue("defaultLength", msg.channel, irc.network).lower()
        return value if value in LENGTHS else "detailed"

    def _selection(self, irc, msg, identity):
        model = self.service.preference(identity, "model") or validate_model(self.registryValue("model"))
        length = self.service.preference(identity, "length") or self._default_length(irc, msg)
        return model, length

    def _generate(self, irc, msg, notice, identity, prompt, remember=True, length_override=None):
        model, length = self._selection(irc, msg, identity)
        result = self.service.generate(self._client(), identity, model, self.registryValue("personality"),
            prompt, remember=remember, daily=self.registryValue("dailyLimit"),
            cooldown=self.registryValue("userCooldown"), max_tokens=self.registryValue("maxTokens"),
            max_lines=self.registryValue("maxLines"), memory_turns=self.registryValue("memoryTurns"),
            length=length_override or length)
        for text in result["lines"]:
            self._reply(irc, msg, notice, "Chat", text)

    def _natural_relay_copy(self, irc, msg):
        if not self.registryValue("relayFilter"):
            return False
        nick = msg.nick.casefold()
        suffix = self.registryValue("peerNickSuffix").casefold()
        return self._relay_echo(irc, msg) or (
            (irc.network.casefold() == self.registryValue("relayNetwork").casefold()
             and nick == self.registryValue("relayNick").casefold()) or
            (irc.network.casefold() == self.registryValue("peerNetwork").casefold()
             and suffix and nick.endswith(suffix)))

    def inFilter(self, irc, msg):
        """Tag clear natural questions before Owner dispatches the message.

        The original message stays unchanged; the dispatcher sees only a
        fixed internal command, never interpolated user text or nested commands.
        """
        if (msg.command != "PRIVMSG" or not msg.channel or len(msg.args) != 2
                or getattr(msg, "isError", False)
                or "batch" in (getattr(msg, "server_tags", {}) or {})
                or msg.nick.casefold() == irc.nick.casefold()
                or "!" not in msg.prefix):
            return msg
        prompt = addressed_prompt(msg.args[1], irc.nick)
        if not prompt or not conversational_question(prompt):
            return msg
        if not self._natural_relay_copy(irc, msg):
            if not self._enabled(irc, msg) or not self.registryValue("addressedChat", msg.channel, irc.network):
                return msg
        # Respect Limnoria's nickname addressing configuration.
        if not callbacks.addressed(irc, msg):
            return msg
        msg.tag("openrouteraiNatural", True)
        msg.tag("addressed", "openrouterai natural")
        return msg

    def natural(self, irc, msg, args):
        """Handle an explicitly addressed conversational question."""
        if not msg.tagged("openrouteraiNatural") or not msg.channel:
            irc.noReply()
            return
        prompt = addressed_prompt(msg.args[1], irc.nick)
        if not prompt or not conversational_question(prompt) or self._natural_relay_copy(irc, msg):
            irc.noReply()
            return
        if not self._enabled(irc, msg) or not self.registryValue("addressedChat", msg.channel, irc.network):
            irc.noReply()
            return
        identity = scope(irc.network, msg.channel, msg.prefix, False)
        try:
            self._generate(irc, msg, False, identity, prompt)
        except AIError as e:
            self._reply(irc, msg, False, "Error", ircutils.bold(ircutils.mircColor(str(e), "red")))

    natural = wrap(natural, [])

    def invalidCommand(self, irc, msg, tokens):
        """Limnoria invokes this only when an addressed message has no valid command."""
        if not msg.channel:
            return
        prompt = addressed_prompt(msg.args[1], irc.nick)
        if not prompt:
            return
        # On a relayed direct address the original network handles the query.
        # Mark the unknown command handled *before* checking local chat settings.
        # Otherwise Limnoria's Misc/Dunno callback emits a duplicate error.
        nick = msg.nick.casefold()
        if self._natural_relay_copy(irc, msg):
            irc.noReply()
            return
        if not self._enabled(irc, msg):
            return
        if not self.registryValue("addressedChat", msg.channel, irc.network):
            return
        if nick == irc.nick.casefold() or "!" not in msg.prefix:
            return
        if getattr(msg, "isError", False) or "batch" in (getattr(msg, "server_tags", {}) or {}):
            return
        identity = scope(irc.network, msg.channel, msg.prefix, False)
        try:
            self._generate(irc, msg, False, identity, prompt)
        except AIError as e:
            # Reply through the command proxy to suppress competing unknown-command replies.
            self._reply(irc, msg, False, "Error", ircutils.bold(ircutils.mircColor(str(e), "red")))

    def ai(self, irc, msg, args, query):
        """[question|chat MESSAGE|once QUESTION|explain TOPIC|code QUESTION|reset|status|models [PAGE]|model [ID]|length [MODE]|usage] [--notice]

        Conversational questions, model selection and answer-length preferences.
        """
        if self._relay_echo(irc, msg):
            return
        query = (query or "").strip()
        notice = query == "--notice" or query.endswith(" --notice")
        if notice:
            query = query[:-len("--notice")].strip()
        words = query.split(None, 1)
        cmd = words[0].casefold() if words else "help"
        tail = words[1] if len(words) > 1 else ""
        def out(title, text):
            self._reply(irc, msg, notice, title, text)
        try:
            if cmd == "help" and not tail:
                out("Help", "ai QUESTION | ai chat MESSAGE | ai once QUESTION | ai explain TOPIC | ai code QUESTION | ai reset")
                out("Help", "ai length [short|normal|detailed|default] | ai short/normal/detailed QUESTION | ai models [PAGE] | ai model [ID|default] | ai status | ai usage | optional --notice")
                return
            if not self._enabled(irc, msg):
                raise AIError("OpenRouterAI is disabled in this channel.")
            identity = scope(irc.network, msg.channel, msg.prefix, notice)
            if cmd in ("reset","status","usage") and tail:
                raise AIError("Usage: ai " + cmd + " [--notice]")
            if cmd == "reset":
                self.service.reset(identity)
                out("Chat", "Conversation reset.")
                return
            if cmd == "length":
                if tail:
                    value = tail.casefold()
                    if value not in (*LENGTHS, "default"):
                        raise AIError("Choose short, normal, detailed or default.")
                    self.service.preference(identity, "length", value)
                out("Length", self._selection(irc, msg, identity)[1].capitalize())
                return
            client = self._client()
            if cmd == "model":
                if tail:
                    value = tail.strip()
                    if value.lower() in ("default", "openrouter/free"):
                        value = value.lower()
                    if value not in ("default", "openrouter/free"):
                        validate_model(value)
                        if value not in self.service.models(client):
                            raise AIError("Choose an available free model from ai models, or default.")
                    self.service.preference(identity, "model", value)
                out("Models", "Selected: " + self._selection(irc, msg, identity)[0])
                return
            if cmd == "models":
                if tail and (not tail.isascii() or not tail.isdigit() or len(tail) > 4):
                    raise AIError("Usage: ai models [PAGE]")
                page = int(tail) if tail else 1
                models = self.service.models(client)
                pages = max(1, (len(models)+5)//6)
                if not 1 <= page <= pages:
                    raise AIError("Choose a page from 1 to " + str(pages) + ".")
                stats = self.service.stats()
                out("Models", "Selected: " + self._selection(irc, msg, identity)[0] + " | Last used: " + (stats[3] or "Not yet used"))
                out("Models", f"Free text models ({page}/{pages}) | Select with !ai model ID | default | openrouter/free")
                for model in models[(page-1)*6:page*6]:
                    out("Models", model)
                if not models:
                    out("Models", "No free text models currently listed.")
                return
            if cmd == "status":
                self.service.info(client)
                out("API", ircutils.bold(ircutils.mircColor("Operational", "green")) + " | OpenRouter | Key accepted")
                return
            if cmd == "usage":
                daily = max(1, min(1000, self.registryValue("dailyLimit")))
                attempted, success, tokens, _, _ = self.service.stats()
                out("Usage", f"Today UTC (this process) | Attempts: {attempted}/{daily} | Answers: {success} | Tokens: {tokens:,}")
                info = self.service.info(client)
                if info["remaining"] is not None and info["limit"] is not None:
                    out("Usage", f"OpenRouter free requests remaining: {info['remaining']}/{info['limit']}")
                return
            length_override = None
            if cmd in LENGTHS:
                if not tail:
                    raise AIError("Usage: ai length " + cmd + " or ai " + cmd + " QUESTION")
                prompt, remember = tail, True
                length_override = cmd
            else:
                prompt, remember = generation_prompt(cmd, tail, query)
            self._generate(irc, msg, notice, identity, prompt, remember, length_override)
        except AIError as e:
            out("Error", ircutils.bold(ircutils.mircColor(str(e), "red")))

    ai = wrap(ai, [optional("text", "")])

Class = OpenRouterAI
