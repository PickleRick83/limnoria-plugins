"""SantaTracker: a festive, offline Santa tracker for Limnoria."""
from supybot import callbacks, conf
from supybot.commands import wrap
from . import tracker


class SantaTracker(callbacks.Plugin):
    """Follow Santa on his fictional Christmas Eve journey around the world."""

    def santa(self, irc, msg, args):
        """takes no arguments

        Reports Santa's current fictional Christmas activity or location.
        """
        try:
            state = conf.supybot.directories.data.dirize("SantaTracker.sqlite3")
            message = tracker.report(state)
            if self.registryValue("colors"):
                message = tracker.festive(message)
        except Exception:
            self.log.exception("SantaTracker could not generate a report")
            irc.error("Santa Tracker is having a snowstorm in mission control. Please try again.")
            return
        irc.reply(message, prefixNick=False)

    santa = wrap(santa)


Class = SantaTracker
