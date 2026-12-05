"""Filter known mirrored channel messages before any normal plugin runs."""
import threading
from collections import Counter
from supybot import callbacks, world
from supybot.commands import wrap, optional
from .rules import parse_channels, source_network, origin_present

class RelayGuard(callbacks.Plugin):
    """Universal relay duplicate suppression for selected shared channels."""
    threaded=False

    def __init__(self,irc):
        super().__init__(irc)
        self._lock=threading.Lock()
        self._dropped=Counter()
        self._passed=0

    def _settings(self):
        values={k:self.registryValue(k) for k in ("enabled","channels","relayNetwork","relayNick","peerNetwork","peerNickSuffix")}
        return dict(enabled=values["enabled"],channels=parse_channels(values["channels"]),
                    relay_network=values["relayNetwork"],relay_nick=values["relayNick"],
                    peer_network=values["peerNetwork"],peer_suffix=values["peerNickSuffix"])

    def inFilter(self,irc,msg):
        """None stops Limnoria's normal callback dispatch for this message."""
        if msg.command!="PRIVMSG" or not msg.args or len(msg.args)<2:
            return msg
        target=msg.args[0]
        # Preserve private messages, notices, JOIN/PART, mode and state events.
        if not irc.isChannel(target):
            return msg
        cfg=self._settings()
        origin=source_network(irc.network,target,msg.nick,**cfg)
        if origin is None:
            return msg
        if not origin_present(world.ircs,origin,target,irc):
            with self._lock:self._passed+=1
            return msg
        with self._lock:
            # Fixed keys only: network pair, never nick, URL, message or password.
            self._dropped[irc.network.casefold()]+=1
        return None

    def relayguard(self,irc,msg,args,action):
        """[status|reset]

        Owner-only relay configuration and aggregate counters. Reply privately.
        """
        if action.lower() not in ("status","reset","help"):
            irc.reply("RelayGuard | status or reset",private=True)
            return
        if action.lower()=="reset":
            with self._lock:
                self._dropped.clear();self._passed=0
            irc.reply("RelayGuard | counters reset",private=True)
            return
        cfg=self._settings()
        with self._lock:
            counts=dict(self._dropped);passed=self._passed
        irc.reply("RelayGuard | "+("ENABLED" if cfg["enabled"] else "DISABLED")+
                  " | Channels: "+(", ".join(sorted(cfg["channels"])) or "(none)")+
                  " | "+cfg["relay_network"]+" ↔ "+cfg["peer_network"],private=True)
        irc.reply("RelayGuard | Suppressed: "+str(sum(counts.values()))+
                  " ("+(", ".join(f"{k}: {v}" for k,v in sorted(counts.items())) or "none")+
                  ") | Passed because origin bot absent: "+str(passed),private=True)

    relayguard=wrap(relayguard,["owner",optional("something","status")])

Class=RelayGuard
