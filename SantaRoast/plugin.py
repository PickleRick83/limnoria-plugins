"""SantaRoast command adapter for Limnoria."""
from supybot import callbacks, conf, ircutils
from supybot.commands import optional, wrap
from . import bank, engine


class SantaRoast(callbacks.Plugin):
    """Santa and his elves deliver playful Christmas-themed roasts."""

    threaded = True

    def santaroast(self, irc, msg, args, text):
        """[category] [nick] | stats | top | categories | optout | optin | version

        Roast yourself or a present channel member. Use santaroast categories
        to see available styles; optout prevents other nicks from targeting you.
        """
        network = irc.network
        target_channel = msg.args[0]
        channel = target_channel if irc.isChannel(target_channel) else None
        scope = channel or "@private"
        store = engine.Store(conf.supybot.directories.data.dirize("SantaRoast.sqlite3"))

        def private(message):
            irc.reply(message, prefixNick=False, private=True)

        try:
            cmd, category, target = engine.parse(text, msg.nick)
            if cmd == "optout" or cmd == "optin":
                store.opt(network, msg.nick, cmd == "optout")
                private("[SantaRoast] You are now opted " + ("out." if cmd == "optout" else "in."))
                return
            if cmd == "help":
                private("[SantaRoast] santaroast [category] [nick] | categories | stats | top | optout | optin | version")
                return
            if cmd == "categories":
                private("[SantaRoast] " + ", ".join(sorted(bank.ALIASES)))
                return
            if cmd == "version":
                private(f"[SantaRoast] {bank.VERSION} | {bank.TOTAL:,} original joke combinations | Offline")
                return
            if channel and not self.registryValue("enabled", channel, network):
                return
            if cmd == "stats":
                total, sent, received = store.stats(network, scope, msg.nick)
                private(f"[SantaRoast] Scope total: {total} | You sent: {sent} | You received: {received}")
                return
            if cmd == "top":
                rows = store.top(network, scope)
                private("[SantaRoast] Most roasted: " + (" | ".join(f"{i}. {n}: {c}" for i,(n,c) in enumerate(rows,1)) if rows else "No roasts yet."))
                return
            if not engine.NICK.fullmatch(target):
                raise engine.RoastError("Invalid IRC nickname.")
            if not ircutils.strEqual(target, msg.nick):
                if not channel:
                    raise engine.RoastError("In a private message you can only roast yourself.")
                members = irc.state.channels[channel].users if channel in irc.state.channels else ()
                target = next((nick for nick in members if ircutils.strEqual(nick, target)), None)
                if target is None:
                    raise engine.RoastError("That nickname must be present in this channel.")
            else:
                target = msg.nick
            kind, joke = store.roast(
                network, scope, msg.nick, target, category,
                self.registryValue("userCooldown"),
                self.registryValue("targetCooldown"),
                self.registryValue("channelCooldown"),
            )
            colors = self.registryValue("colors", channel, network) if channel else self.registryValue("colors")
            irc.reply(engine.format_roast(target, kind, joke, colors), prefixNick=False)
        except engine.RoastError as error:
            private("[SantaRoast] " + str(error))
        except Exception:
            self.log.exception("SantaRoast command failed")
            private("[SantaRoast] The elves are investigating a workshop malfunction. Try again later.")

    santaroast = wrap(santaroast, [optional("text", "")])


Class = SantaRoast
