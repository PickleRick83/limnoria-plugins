"""Bible study, scripture search and historical reference for Limnoria."""
from datetime import datetime, timezone
from pathlib import Path
import re
import threading
import unicodedata

from supybot import callbacks, conf, ircdb, ircmsgs, ircutils, world
from supybot.commands import wrap, optional

from .core import BibleError, Scripture, BOOKS, VERSIONS, Reference, book_id, version_code, reference, paged, daily_ref, format_ref
from .history import book_note, CATALOG, find_entry, HISTORICAL_SOURCES, TOPICS, CONTEXT_NOTES
from .daily import DailyStore, utc_time

LABELS = {"verse":"green","compare":"green","daily":"green","search":"blue","history":"purple","person":"purple",
          "place":"purple","event":"purple","dictionary":"blue","book":"blue","context":"blue","topic":"blue","error":"red"}

def safe_text(text):
    return " ".join("".join(" " if unicodedata.category(c).startswith("C") else c for c in str(text)).split())

def split_bytes(text, maximum=320):
    """Split at word boundaries when possible; never silently truncate a verse."""
    remaining=safe_text(text)
    result=[]
    while len(remaining.encode("utf-8"))>maximum:
        cut=remaining.encode("utf-8")[:maximum].decode("utf-8","ignore")
        i=cut.rfind(" ")
        if i>0:
            cut=cut[:i]
        result.append(cut)
        remaining=remaining[len(cut):].lstrip()
    if remaining or not result:
        result.append(remaining)
    return result

def _parse_options(text):
    if len(text)>450:
        raise BibleError("Command is too long.")
    words=text.split()
    notice=False;page=1;testament=None;version=None
    remaining=[]
    while words:
        item=words.pop(0)
        if item=="--notice":
            notice=True
        elif item=="--page":
            if not words or not re.fullmatch(r"[1-9]\d{0,4}",words[0]):
                raise BibleError("Use --page followed by a positive number.")
            page=int(words.pop(0))
        elif item=="--version":
            if not words:raise BibleError("Use --version KJV, WEB or ASV.")
            version=version_code(words.pop(0))
        elif item in ("--ot","--nt"):
            value=item[2:].upper()
            if testament and testament!=value:raise BibleError("Choose only --ot or --nt.")
            testament=value
        elif item.startswith("--"):
            raise BibleError("Unknown option. Use !bible help.")
        else:
            remaining.append(item)
    return remaining,notice,page,testament,version

class Bible(callbacks.Plugin):
    """Offline Bible translations, concordance, biblical history, and optional daily verses."""
    threaded=True

    def __init__(self,irc):
        super().__init__(irc)
        self._scripture=Scripture()
        self._stop=threading.Event()
        self._store=None
        try:
            self._store=DailyStore(Path(conf.supybot.directories.data())/"Bible-daily.json")
        except BibleError:
            self.log.warning("Bible daily settings could not be loaded; automatic messages disabled.")
        self._worker=threading.Thread(target=self._loop,name="Bible-daily",daemon=True)
        self._worker.start()

    def die(self):
        self._stop.set()
        self._worker.join(timeout=2)
        super().die()

    @staticmethod
    def _joined(network,channel):
        for conn in tuple(world.ircs):
            if conn.network.casefold()!=network.casefold() or not getattr(conn,"afterConnect",False) or getattr(conn,"zombie",False):
                continue
            try:
                if conn.nick in conn.state.channels[channel].users:
                    return conn
            except (KeyError,AttributeError,TypeError):
                continue
        return None

    def _format(self,label,text):
        labelname="Bible "+label
        if self.registryValue("color"):
            labelname=ircutils.bold(ircutils.mircColor(labelname,LABELS.get(label.casefold(),"blue")))
        return [labelname+" | "+piece for piece in split_bytes(text)]

    def _version(self,channel,network):
        try:
            return version_code(self.registryValue("defaultVersion",channel,network))
        except BibleError:
            return "KJV"

    def _loop(self):
        while not self._stop.wait(15):
            if not self._store:
                continue
            try:
                now=datetime.now(timezone.utc)
                for target in self._store.targets():
                    if self._stop.is_set():return
                    if target["last"]==now.date().isoformat() or now.strftime("%H:%M")<target["time"]:
                        continue
                    network,channel=target["network"],target["channel"]
                    conn=self._joined(network,channel)
                    if conn is None or not self.registryValue("enabled",channel,network):
                        continue
                    version=self._version(channel,network)
                    ref=daily_ref(now.date())
                    rows=self._scripture.passage(version,ref)
                    if not rows or not rows[0][3]:
                        continue
                    lines=self._format("Daily",f"{format_ref(rows[0])} ({version}) | {rows[0][3]}")
                    if not self._stop.is_set() and self._store.claim(target,now):
                        for line in lines:
                            conn.queueMsg(ircmsgs.privmsg(channel,line))
            except (BibleError,OSError,ValueError,AttributeError,TypeError) as exc:
                self.log.warning("Bible daily worker failed (%s).",type(exc).__name__)
            except Exception as exc:
                self.log.warning("Bible daily worker error (%s).",type(exc).__name__)

    def bible(self,irc,msg,args,query):
        """[reference|search|compare|daily|random|history|person|place|event|book|dictionary|topic|context|help] ... [--notice]

        Read Bible verses and explore historical background. Uses bundled KJV, WEB and ASV.
        """
        notice="--notice" in (query or "").split()

        def out(label,text):
            for line in self._format(label,text):
                if notice:
                    irc.queueMsg(ircmsgs.notice(msg.nick,line))
                else:
                    irc.reply(line,prefixNick=False)

        def one(row,version,label="Verse"):
            verse=row[3] or "(No main verse text at this number in the bundled edition.)"
            out(label,f"{format_ref(row)} ({version}) | {verse}")

        def listing(label,rows,page,formatter,size=3):
            chunk,count,pages=paged(rows,page,size)
            out(label,f"{count:,} results | Page {page}/{pages}")
            for row in chunk:
                formatter(row)

        try:
            words,notice,page,testament,explicit_version=_parse_options(query or "")
            cmd=words[0].casefold() if words else "help"
            known={"help","status","versions","sources","verse","chapter","search","concordance","compare","daily","random","history","timeline","person","people","place","places","event","events","dictionary","define","book","books","topic","topics","context","commentary"}
            if not self.registryValue("enabled",msg.channel,irc.network):
                if not (cmd=="daily" and len(words)>1 and words[1].casefold() in ("off","status")):
                    raise BibleError("Bible is disabled in this channel.")
            if cmd in known:
                words=words[1:]
            else:
                cmd="verse"
            if cmd=="daily" and words and words[0].casefold() in ("on","off","status"):
                notice=True
                if not ircdb.checkCapability(msg.prefix,"owner"):
                    raise BibleError("Bot owner permission required for daily announcements.")
                if self._store is None:
                    raise BibleError("Daily settings are unavailable; inspect the bot log.")
                action=words.pop(0).casefold()
                channel=msg.channel
                if not channel:
                    if not words or not irc.isChannel(words[-1]):
                        raise BibleError("In PM append #channel, e.g. bible daily on 14:00 #channel")
                    channel=words.pop()
                if not irc.isChannel(channel) or len(channel)>200 or any(ord(c)<33 for c in channel):
                    raise BibleError("Invalid destination channel.")
                if action=="on":
                    if len(words)>1:
                        raise BibleError("Usage: !bible daily on [HH:MM UTC] [#channel]")
                    if self._joined(irc.network,channel) is None:
                        raise BibleError("Bot must be joined to the destination channel.")
                    record=self._store.change(irc.network,channel,True,words[0] if words else None)
                elif action=="off":
                    if words:raise BibleError("Usage: !bible daily off [#channel]")
                    record=self._store.change(irc.network,channel,False)
                else:
                    if words:raise BibleError("Usage: !bible daily status [#channel]")
                    record=self._store.get(channel)
                if not record:
                    out("Daily","Disabled | no announcement route configured.")
                else:
                    out("Daily",("Enabled" if record["enabled"] else "Disabled")+f" | {record['network']} {record['channel']} | {record['time']} UTC | Last date: {record['last'] or 'none'}")
                return
            if cmd in {"verse","chapter","search","concordance","random","context","commentary","daily","book","books","compare"}:
                if words and words[0].upper() in VERSIONS:
                    explicit_version=version_code(words.pop(0))
                elif words and words[-1].upper() in VERSIONS:
                    explicit_version=version_code(words.pop())
            version=explicit_version or self._version(msg.channel,irc.network)
            if cmd=="help":
                out("Help","!bible John 3:16 [KJV|WEB|ASV] | verse <ref> | chapter <book chapter> | compare <ref> | context <ref> | commentary <ref>")
                out("Help","search <word/phrase> | concordance <word> | random [OT|NT] | daily | versions | books [OT|NT] | book <name>")
                out("Help","history [event] | person <name> | place <name> | event <name> | dictionary <term> | topic <name> | sources | status")
                out("Help","Use --page N, --version KJV, --ot/--nt for search, --notice for private notice. Owner: daily on [HH:MM UTC], off, status; in PM append #channel.")
                return
            if cmd=="status":
                counts=self._scripture.counts()
                out("Status","OFFLINE | "+ " | ".join(f"{v}: {counts.get(v,0):,} verse records" for v in VERSIONS))
                out("Status","66 books per translation | "+ " | ".join(f"{len(rows)} {k} entries" for k,rows in CATALOG.items())+f" | {len(TOPICS)} topics")
                return
            if cmd=="versions":
                for code,label in VERSIONS.items():
                    out("Version",f"{code} | {label}"+(" | default" if code==version else ""))
                return
            if cmd=="sources":
                out("Sources","Scripture: public-domain translations from Scrollmapper's 2024 data release | https://github.com/scrollmapper/bible_databases/tree/2024")
                out("Sources","Original literary and historical notes cite Bible passages; dated historical entries additionally cite museum references. No live API or AI-generated answers.")
                return
            if cmd in ("verse","chapter"):
                if not words:raise BibleError("Usage: !bible John 3:16 or !bible Psalm 23")
                ref=reference(" ".join(words));rows=self._scripture.passage(version,ref)
                if not rows:
                    out("Verse",f"{ref.display()} | No numbered verse in {version}.");return
                if len(rows)==1:
                    if page!=1:raise BibleError("Choose page 1.")
                    one(rows[0],version)
                else:
                    listing("Passage",rows,page,lambda r:one(r,version))
                return
            if cmd=="compare":
                ref=reference(" ".join(words))
                if ref.start is None:raise BibleError("Compare a verse or a verse range, e.g. !bible compare John 3:16")
                numbers=list(range(ref.start,ref.end+1))
                selected,count,pages=paged(numbers,page,1)
                n=selected[0]
                if count>1:out("Compare",f"{ref.display()} | Page {page}/{pages}")
                valid=0
                for code in VERSIONS:
                    try:
                        rows=self._scripture.passage(code,Reference(ref.book,ref.chapter,n,n))
                    except BibleError:
                        rows=[]
                    if rows:
                        valid+=1;one(rows[0],code,"Compare")
                    else:out("Compare",f"{ref.name} {ref.chapter}:{n} ({code}) | Unavailable.")
                if not valid:raise BibleError("Reference does not exist in the bundled editions.")
                return
            if cmd in ("search","concordance"):
                term=" ".join(words)
                rows=self._scripture.search(version,term,cmd=="concordance",testament)
                out("Search",f"{version} | {safe_text(term)} | {testament or 'All books'} | "+("Whole-word" if cmd=="concordance" else "Literal phrase"))
                listing("Search",rows,page,lambda r:one(r,version,"Match"))
                return
            if cmd=="random":
                if words:
                    if len(words)!=1 or words[0].upper() not in ("OT","NT"):raise BibleError("Usage: !bible random [OT|NT] [version]")
                    testament=words[0].upper()
                one(self._scripture.random(version,testament),version,"Random")
                return
            if cmd=="daily":
                if words:raise BibleError("Usage: !bible daily [version]")
                today=datetime.now(timezone.utc).date()
                rows=self._scripture.passage(version,daily_ref(today))
                if not rows:raise BibleError("Daily verse is unavailable.")
                one(rows[0],version,"Daily")
                return
            if cmd=="books":
                if words:
                    if len(words)!=1 or words[0].upper() not in ("OT","NT"):raise BibleError("Usage: !bible books [OT|NT] [--page N]")
                    testament=words[0].upper()
                rows=list(enumerate(BOOKS,1))
                if testament=="OT":rows=rows[:39]
                elif testament=="NT":rows=rows[39:]
                chunk,count,pages=paged(rows,page,12)
                out("Books",f"{count} books | Page {page}/{pages} | "+", ".join(f"{i}. {b}" for i,b in chunk[:6]))
                if len(chunk)>6:out("Books",", ".join(f"{i}. {b}" for i,b in chunk[6:]))
                return
            if cmd=="book":
                name,group,note=book_note(" ".join(words));chapters,verses=self._scripture.book_stats(version,book_id(name))
                out("Book",f"{name} | {group} | {chapters} chapters, {verses} verse records ({version})")
                out("Book",note)
                return
            if cmd in ("context","commentary"):
                ref=reference(" ".join(words));rows=self._scripture.passage(version,ref)
                if not rows:raise BibleError("Reference unavailable.")
                name,group,note=book_note(ref.name)
                out("Context",f"{ref.display()} | {group} | {note}")
                extra=CONTEXT_NOTES.get((ref.book,ref.chapter))
                if extra:
                    out("Context",f"{extra[0]} | {extra[1]}")
                elif cmd=="commentary":
                    out("Context","No specific literary commentary in this edition; here is the surrounding scripture.")
                allrows=self._scripture.passage(version,Reference(ref.book,ref.chapter))
                start=ref.start or allrows[0][2];end=ref.end or start
                nearby=[r for r in allrows if max(1,start-1)<=r[2]<=end+1]
                listing("Context",nearby,page,lambda r:one(r,version))
                return
            if cmd in ("history","timeline") and not words:
                listing("History",CATALOG["event"],page,lambda x:out("History",f"{x[0]} | {x[2]} | {x[4]}"),4)
                return
            category={"history":"event","timeline":"event","people":"person","places":"place","events":"event","define":"dictionary"}.get(cmd,cmd)
            if category in CATALOG:
                term=" ".join(words)
                matches=find_entry(category,term)
                if not matches:raise BibleError(f"No {category} entry for {safe_text(term)}. Use !bible {category} to browse.")
                label=category.title()
                if not term or len(matches)>1:
                    listing(label,matches,page,lambda x:out(label,x[0]),5)
                else:
                    x=matches[0]
                    if category=="event":
                        out(label,f"{x[0]} | {x[2]} | {x[3]}")
                        out("Reading",x[4])
                        if x[5]:out("Source",HISTORICAL_SOURCES[x[5]])
                    else:
                        out(label,f"{x[0]} | {x[2]}")
                        out("Reading",x[3])
                        if category=="person" and x[0]=="Cyrus the Great":out("Source",HISTORICAL_SOURCES["cyrus"])
                return
            if cmd in ("topic","topics"):
                term=" ".join(words).casefold()
                if not term:
                    listing("Topic",sorted(TOPICS),page,lambda x:out("Topic",x),5)
                elif term in TOPICS:
                    title,refs=TOPICS[term];out("Topic",f"{title} | Suggested reading: {refs}")
                else:raise BibleError("Topic not found; use !bible topics.")
                return
            raise BibleError("Unknown command. Use !bible help.")
        except BibleError as exc:
            out("Error",str(exc))
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            self.log.warning("Bible command failed (%s).",type(exc).__name__)
            out("Error","Unable to complete the command. Check syntax or try again.")
    bible=wrap(bible,[optional("text","")])

Class=Bible
