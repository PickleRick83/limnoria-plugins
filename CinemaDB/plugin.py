"""CinemaDB command interface. Lookups are live, and transient only."""
import math
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from supybot import callbacks, conf, ircmsgs, world
from supybot.commands import optional, wrap
from .client import Client, CinemaError, read_key
from .presentation import Format, parse, MAX_LINE
from .relay import parse_channels, source_network, origin_present

class CinemaDB(callbacks.Plugin):
    """Live movie and TV information via OMDb; no result storage."""
    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.Lock()
        self._active = set()
        self._last = {}
        self._utc_day = None
        self._requests = 0
        self._stop = threading.Event()

    def die(self):
        self._stop.set()
        super().die()

    def _relayed(self, irc, msg):
        if not msg.channel:
            return False
        origin=source_network(irc.network,msg.channel,msg.nick,
            enabled=self.registryValue("relayFilter"),
            channels=parse_channels(self.registryValue("relayChannels")),
            relay_network=self.registryValue("relayNetwork"),
            relay_nick=self.registryValue("relayNick"),
            peer_network=self.registryValue("peerNetwork"),
            peer_suffix=self.registryValue("peerNickSuffix"))
        return bool(origin and origin_present(world.ircs,origin,msg.channel,irc))

    def _client(self):
        path=Path(self.registryValue("keyFile")).expanduser()
        if not path.is_absolute():
            path=Path(conf.supybot.directories.data())/path
        return Client(read_key(path),self.registryValue("timeout"))

    def _request(self, method, *args, **kwargs):
        day=datetime.now(timezone.utc).date()
        with self._lock:
            if self._utc_day!=day:
                self._utc_day=day
                self._requests=0
            if self._requests>=self.registryValue("dailyLimit"):
                raise CinemaError("Local daily request cap reached; try after midnight UTC.")
            self._requests+=1
        return method(*args,**kwargs)

    def _begin(self, target, user):
        now=time.monotonic()
        cooldown=min(300, self.registryValue("cooldown"))
        with self._lock:
            # Only rate-limiting metadata is kept, never lookup data.
            self._last={k:v for k,v in self._last.items() if now-v<max(cooldown, 1)}
            if target in self._active or len(self._active)>=4:
                return False
            if cooldown and (target,user) in self._last:
                return False
            if len(self._last)>=2048:
                return False
            self._active.add(target)
            self._last[(target,user)]=now
        return True

    def _end(self, target):
        with self._lock:
            self._active.discard(target)

    def _send(self, irc, msg, lines, notice):
        seconds=self.registryValue("messageDelay")
        delay=0 if not math.isfinite(seconds) else max(0,min(5,seconds))
        for index,line in enumerate(lines[:6]):
            if self._stop.is_set() or (index and self._stop.wait(delay)):
                return
            # IRC line limit: preserve formatting reset even with hostile long fields.
            encoded=line.encode("utf-8")
            if len(encoded)>MAX_LINE:
                line=encoded[:MAX_LINE-4].decode("utf-8","ignore").rstrip()+"…\x0f"
            if notice:
                irc.queueMsg(ircmsgs.notice(msg.nick,line))
            else:
                irc.reply(line,prefixNick=False)

    def _help(self, fmt, kind):
        lines=[]
        if kind in ("movie","general"):
            lines.append(fmt.head("Movies","!movie <title> [year] | search, cast, plot, ratings, awards, boxoffice, imdb <ttID>"))
        if kind in ("series","general"):
            lines.append(fmt.head("TV","!tv <title> | search, cast, plot, ratings, awards, imdb <ttID>, seasons"))
            lines.append(fmt.head("Episodes","!tv season <title> <season> | !tv episode <title> <season> <episode>"))
        lines.append(fmt.head("Options","--year YYYY | --page N (search/season) | --notice | !cinema status"))
        return lines

    def _execute(self, kind, query, fmt):
        mode,title,opts,season,episode=parse(query,kind)
        if mode=="help":
            return self._help(fmt,kind)
        client=self._client()
        if mode=="status":
            self._request(client.lookup,"tt0816692","movie")
            return [fmt.head("API","OMDb | Operational | Live HTTPS lookup","03")]
        def lookup(title, year):
            if mode=="search":
                return self._request(client.search,title,kind,year,opts["page"])
            return self._request(client.lookup,title,kind,year,season=season,episode=episode,
                                 plot="full" if mode=="plot" else "short")
        try:
            data=lookup(title,opts["year"])
        except CinemaError as exc:
            if opts.get("fallback") and str(exc).startswith("No matching title"):
                data=lookup(opts["fallback"],None)
            else:
                raise
        if mode=="search":
            return fmt.search(data,opts["page"],kind,title)
        if mode=="season":
            return fmt.season(data,opts["page"])
        return fmt.details("summary" if mode in ("imdb","episode") else mode,data,kind)

    def _run(self, irc, msg, query, kind):
        if self._relayed(irc,msg) or not self.registryValue("enabled",msg.channel):
            return
        notice="--notice" in (query or "").split()
        target=(irc.network.casefold(),(msg.nick if notice or not msg.channel else msg.channel).casefold())
        user=msg.nick.casefold()
        # Ignore repeated commands while an answer is active or cooldown is in effect.
        # Silent throttling avoids generating more IRC messages during floods.
        if not self._begin(target,user):
            return
        fmt=Format(self.registryValue("color",msg.channel))
        try:
            lines=self._execute(kind,query or "",fmt)
            self._send(irc,msg,lines,notice)
        except CinemaError as exc:
            self._send(irc,msg,[fmt.head("Error",str(exc),"04")],notice)
        except Exception as exc:
            self.log.warning("CinemaDB lookup failed (%s).",type(exc).__name__)
            self._send(irc,msg,[fmt.head("Error","Lookup unavailable. Please try again later.","04")],notice)
        finally:
            self._end(target)

    def movie(self, irc, msg, args, query):
        """[title | search | cast | plot | ratings | awards | boxoffice | imdb | help] ... [--notice]

        Live movie information via OMDb. Use movie help for examples.
        """
        self._run(irc,msg,query,"movie")
    movie=wrap(movie,[optional("text","")])

    def tv(self, irc, msg, args, query):
        """[title | search | cast | plot | ratings | awards | seasons | season | episode | imdb | help] ... [--notice]

        Live television information via OMDb. Use tv help for examples.
        """
        self._run(irc,msg,query,"series")
    tv=wrap(tv,[optional("text","")])

    def cinema(self, irc, msg, args, query):
        """[help|status] [--notice]

        Show CinemaDB command help or check OMDb availability.
        """
        self._run(irc,msg,query,"general")
    cinema=wrap(cinema,[optional("text","")])

Class=CinemaDB
