"""Read-only vulnerability intelligence and opt-in announcements for Limnoria."""
import math
from pathlib import Path
import re
import threading
import time
from supybot import callbacks, conf, ircdb, ircmsgs, ircutils, world
from supybot.commands import wrap, optional
from .client import Client, CyberError, CVE_RE, RELEASES, SOURCE_NAMES, cve_id, clean
from .alerts import AlertStore, watched

COLORS={"CRITICAL":"red","HIGH":"red","MEDIUM":"orange","LOW":"green","NONE":"green","UNSCORED":"dark grey","FIXED":"green","NOT AFFECTED":"green","VULNERABLE":"red","UNDER INVESTIGATION":"orange","UNKNOWN":"dark grey"}
def cve_url(ident):return "https://www.cve.org/CVERecord?id="+ident
def dsa_url(ident):return "https://security-tracker.debian.org/tracker/"+ident
def cvss(row):
    if row["score"] is None:return "CVSS unscored"
    return f'{row["severity"]} {row["score"]:.1f} (CVSS {row["version"]})'
def split_page(words):
    words=list(words);page=1
    if words and re.fullmatch(r"[1-9][0-9]{0,3}",words[-1]):
        page=int(words.pop())
    if page>4000:raise CyberError("Page limit is 4000")
    return words,page
def page_rows(rows,page,size=5):
    pages=max(1,math.ceil(len(rows)/size))
    if not 1<=page<=pages:raise CyberError(f"Choose page 1–{pages}")
    return rows[(page-1)*size:page*size],f"{len(rows)} results | Page {page}/{pages}"
def debian_state(record):
    status,fixed,urgency=record
    if status=="resolved":
        label="NOT AFFECTED" if fixed=="0" else "FIXED"
    elif status=="open":label="VULNERABLE"
    elif status=="undetermined":label="UNDER INVESTIGATION"
    else:label="UNKNOWN"
    return label,fixed,urgency

class CyberWatch(callbacks.Plugin):
    """CVE, exploited-vulnerability catalog, EPSS and Debian security."""
    threaded=True
    def __init__(self,irc):
        super().__init__(irc)
        self._client_lock=threading.Lock()
        self._client_obj=None
        self._store=AlertStore(Path(conf.supybot.directories.data())/"CyberWatch-alerts.json")
        self._stop=threading.Event()
        self._next={}
        self._worker=threading.Thread(target=self._loop,name="CyberWatch-alerts",daemon=True)
        self._worker.start()

    def die(self):
        self._stop.set()
        super().die()

    def _client(self):
        key=self.registryValue("nvdKeyFile").strip()
        path=None if not key else Path(key)
        if path is not None and not path.is_absolute():path=Path(conf.supybot.directories.data())/path
        with self._client_lock:
            if self._client_obj is None or self._client_obj.keyfile!=path:self._client_obj=Client(path)
            return self._client_obj

    @staticmethod
    def _joined(target):
        for conn in tuple(world.ircs):
            if conn.network.casefold()!=target["network"].casefold() or not getattr(conn,"afterConnect",False) or getattr(conn,"zombie",False):continue
            try:
                if conn.nick in conn.state.channels[target["channel"]].users:return conn
            except (AttributeError,KeyError,TypeError):continue
        return None

    def _loop(self):
        # A dedicated worker; no provider requests while announcements are disabled.
        while not self._stop.wait(5):
            try:
                now=time.monotonic()
                for target in self._store.targets():
                    key=(target["network"],target["channel"].casefold(),target["revision"])
                    if now<self._next.get(key,0) or not self._joined(target):continue
                    self._next={k:v for k,v in self._next.items() if k[:2]!=key[:2]}
                    self._next[key]=now+target["interval"]*60
                    self._poll(target)
                    if self._stop.is_set():return
            except Exception as exc:
                # Avoid logging request content, credentials or raw provider data.
                self.log.warning("CyberWatch alert poll failed (%s).",type(exc).__name__)

    def _poll(self,target):
        c=self._client()
        remaining=3
        feeds=[
            ("kev",lambda:[(r["id"],f'{r["id"]} | {r["vendor"]} {r["product"]} | Added {r["added"]} | CISA KEV | {cve_url(r["id"])}') for r in c.kev()]),
            ("dsa",lambda:[(r["id"],f'{r["id"]} | {r["package"]} | {r["date"]} | Debian security advisory | {dsa_url(r["id"])}') for r in c.dsa()[:200]]),
        ]
        if target["watch"]:
            feeds.append(("critical",lambda:[(r["id"],f'{r["id"]} | {cvss(r)} | Watched product | {clean(r["description"],100)} | {cve_url(r["id"])}') for r in c.recent(critical=True,days=2,modified=True) if watched(r,target["watch"])]))
        for source,fetch in feeds:
            if self._stop.is_set() or not self._joined(target):return
            try:
                records=fetch()
                conn=self._joined(target)
                if self._stop.is_set() or conn is None:return
                def send(line):
                    if not self._stop.is_set():
                        body=clean(line,330).encode("utf-8")
                        if len(body)>345:body=body[:342]+"...".encode()
                        conn.queueMsg(ircmsgs.privmsg(target["channel"],ircutils.bold(ircutils.mircColor("CyberWatch ALERT","red"))+" | "+body.decode("utf-8","ignore")))
                remaining-=self._store.apply_snapshot(target,source,records,remaining,send)
            except CyberError as exc:
                self.log.warning("CyberWatch %s alert feed unavailable.",source)
            except Exception as exc:self.log.warning("CyberWatch %s alert feed failed (%s).",source,type(exc).__name__)

    def cyber(self,irc,msg,args,query):
        """[cve|search|latest|critical|kev|epss|history|references|debian|alerts|watch|interval|status|help] ... [--notice]

        Public defensive vulnerability intelligence. Alert controls require owner.
        """
        words=(query or "").strip().split()
        notice="--notice" in words
        words=[w for w in words if w!="--notice"]
        cmd=words.pop(0).casefold() if words else "summary"
        def out(label,text,color="blue"):
            # Bound IRC lines including UTF-8 multibyte characters.
            text=clean(text,450)
            b=text.encode("utf-8")
            if len(b)>345:text=b[:342].decode("utf-8","ignore")+"..."
            line=ircutils.bold(ircutils.mircColor("CyberWatch "+label,color))+" | "+text
            if notice:irc.queueMsg(ircmsgs.notice(msg.nick,line))
            else:irc.reply(line,prefixNick=False)
        def require(n,syntax):
            if len(words)!=n:raise CyberError("Usage: !cyber "+syntax)
        def pageout(label,rows,page,format_):
            part,heading=page_rows(rows,page)
            out(label,heading)
            for r in part:
                value=format_(r)
                if isinstance(value,tuple):out(label,*value)
                else:out(label,value)
            if not part:out(label,"No matching records returned.")
        def cve_line(r):
            return (f'{r["id"]} | {cvss(r)} | {r["published"][:10] or "date unknown"} | {clean(r["description"],125)}',COLORS.get(r["severity"],"blue"))
        def dsa_line(r):
            versions="; ".join(f"{k}: {v}" for k,v in r["releases"].items()) or "See advisory"
            return f'{r["id"]} | {r["package"]} | {r["date"]} | {versions} | {dsa_url(r["id"])}'
        def kev_line(r):
            return f'{r["id"]} | {r["vendor"]} {r["product"]} | Added {r["added"]} | CISA due {r["due"]}'
        try:
            if cmd in ("help","list"):
                require(0,"help")
                out("Help","cve <ID> | search <keyword> [page] | latest [page] | critical [page] | references <ID> | status")
                out("Help","kev [vendor/product/ID] [page] | epss <ID> | history <ID> [page] | debian [release] [package/ID] [page]")
                out("Help","alerts on/off/status | watch add/remove/list | interval <minutes> (owner) | PM: append #channel | Optional --notice")
                return
            if cmd in ("alerts","watch","interval"):
                if not ircdb.checkCapability(msg.prefix,"owner"):raise CyberError("Bot owner permission required for alert settings")
                # Management results are always private notices.
                notice=True
                channel=msg.channel;network=irc.network
                if not channel:
                    # A private owner command must name a channel on the
                    # current network, as its final argument.
                    if not words or not irc.isChannel(words[-1]):
                        raise CyberError("In private, append #channel, e.g. cyber alerts on #channel")
                    channel=words.pop()
                    if not channel.startswith(("#","&","+","!")) or len(channel)>200 or any(ord(c)<33 for c in channel):
                        raise CyberError("Invalid destination channel")
                    if cmd=="alerts" and len(words)==1 and words[0].lower()=="on" and self._joined({"network":network,"channel":channel}) is None:
                        raise CyberError("Bot is not connected and joined to that destination channel")
                if cmd=="alerts":
                    require(1,"alerts on|off|status")
                    action=words[0].lower()
                    if action not in ("on","off","status"):raise CyberError("Usage: !cyber alerts on|off|status")
                    v=self._store.status(channel) if action=="status" else self._store.change(channel,network,action)
                    if not v:out("Alerts",f"{channel} | Disabled | no configured destination | Poll interval: 30 min");return
                    out("Alerts",f'{"ENABLED" if v["enabled"] else "DISABLED"} | Origin: {v["network"]} {v["channel"]} | Interval: {v["interval"]} min | Watch terms: {len(v["watch"])} | Baselines: {", ".join(sorted(v["seen"])) or "pending"}')
                elif cmd=="interval":
                    require(1,"interval <15–1440>")
                    if not re.fullmatch(r"\d{1,4}",words[0]):raise CyberError("Interval must be 15–1440 minutes")
                    v=self._store.change(channel,network,"interval",int(words[0]));out("Alerts",f'{channel} | Polling interval: {v["interval"]} min')
                else:
                    if not words:raise CyberError("Usage: !cyber watch add|remove|list")
                    action=words.pop(0).lower()
                    if action=="list" and not words:
                        v=self._store.status(channel);out("Watch",channel+" | "+(", ".join(v["watch"]) if v and v["watch"] else "No watched products"))
                    elif action in ("add","remove") and words:
                        v=self._store.change(channel,network,action," ".join(words));out("Watch",f'{channel} | {len(v["watch"])} watched products | critical alert baseline reset')
                    else:raise CyberError("Usage: !cyber watch add|remove <product>, or watch list")
                return
            if not self.registryValue("enabled",msg.channel,irc.network):raise CyberError("CyberWatch is disabled in this channel")
            c=self._client()
            if cmd=="status":
                require(0,"status")
                for i in range(0,len(SOURCE_NAMES),2):
                    out("Status"," | ".join(f"{name}: {c.health.get(name,'Not checked')}" for name in SOURCE_NAMES[i:i+2]))
                return
            if cmd=="summary":
                require(0,"summary")
                try:
                    for row in c.kev()[:2]:out("KEV",kev_line(row),"red")
                except CyberError:out("KEV","Temporarily unavailable","red")
                try:
                    for row in c.dsa()[:2]:out("Debian",dsa_line(row))
                except CyberError:out("Debian","Temporarily unavailable","red")
                return
            if cmd in ("cve","references"):
                require(1,cmd+" <CVE-ID>")
                ident=cve_id(words[0]);r=c.lookup(ident)
                if cmd=="references":
                    out("References",cve_url(ident))
                    for link in r["refs"][:4]:out("Reference",link)
                    if not r["refs"]:out("References","No tagged vendor/patch references returned; use the official CVE record.")
                    return
                out("CVE",f'{ident} | {cvss(r)} | {r["status"]} | {r["source"]}',COLORS.get(r["severity"],"blue"))
                out("Description",r["description"] or "Unavailable")
                out("Dates",f'Published: {r["published"][:10] or "unknown"} | Modified: {r["modified"][:10] or "unknown"} | CVSS assessor: {r["authority"] or "unavailable"}')
                try:
                    kev=next((v for v in c.kev() if v["id"]==ident),None)
                    if kev:out("KEV",f'LISTED | Added {kev["added"]} | CISA due {kev["due"]} | Ransomware: {kev["ransomware"]}',"red");out("Action",kev["action"] or "Consult vendor advice")
                    else:out("KEV","Not listed in current catalog; does not prove absence of exploitation")
                except CyberError:out("KEV","Unavailable; exploitation status unknown")
                try:
                    eps=c.epss(ident)
                    if eps:
                        d,v,p=eps[0];out("EPSS",f'{v*100:.3f}% estimated exploitation in next 30 days | Percentile {p*100:.2f}% | {d} | FIRST')
                    else:out("EPSS","No published score")
                except CyberError:out("EPSS","Unavailable")
                out("Reference",cve_url(ident));return
            if cmd in ("search","latest","critical"):
                w,page=split_page(words)
                if cmd=="search":
                    q=" ".join(w)
                    if not 2<=len(q)<=80:raise CyberError("Usage: !cyber search <keyword> [page]")
                    result=c.recent(q,days=14)
                    out("Search","NVD keyword matches, published in the last 14 days; not an installed-version check")
                else:
                    if w:raise CyberError("Usage: !cyber "+cmd+" [page]")
                    result=c.recent(critical=cmd=="critical",days=1 if cmd=="latest" else 7)
                    out("NVD","Published in last "+("24 hours" if cmd=="latest" else "7 days; critical CVSS v3/v4"))
                pageout("CVE",result,page,cve_line);return
            if cmd=="kev":
                w,page=split_page(words);q=" ".join(w).casefold()
                if len(q)>80:raise CyberError("Search term too long")
                rows=c.kev()
                if CVE_RE.fullmatch(q):
                    r=next((v for v in rows if v["id"]==q.upper()),None)
                    if r:
                        out("KEV",kev_line(r),"red");out("Action",r["action"] or "Consult CISA advisory");out("Risk","Ransomware campaign use: "+r["ransomware"]);out("Reference","https://www.cisa.gov/known-exploited-vulnerabilities-catalog")
                    else:out("KEV",q.upper()+" | Not listed; exploitation not ruled out")
                    return
                if q:rows=[r for r in rows if q in (r["vendor"]+" "+r["product"]+" "+r["title"]).casefold()]
                pageout("KEV",rows,page,kev_line);return
            if cmd in ("epss","history"):
                w,page=split_page(words)
                if len(w)!=1:raise CyberError("Usage: !cyber "+cmd+" <CVE-ID> [page]")
                ident=cve_id(w[0]);rows=c.epss(ident,cmd=="history")
                if not rows:out("EPSS","No published score for "+ident);return
                out("EPSS",ident+" | Estimated exploitation probability in next 30 days | FIRST")
                pageout("EPSS",rows,page,lambda x:f"{x[0]} | {x[1]*100:.3f}% | Percentile {x[2]*100:.2f}%");return
            if cmd=="debian":
                w,page=split_page(words)
                release=w.pop(0).lower() if w and w[0].lower() in RELEASES else None
                if not w:
                    rows=c.dsa();rows=[r for r in rows if not release or release in r["releases"]]
                    pageout("Debian",rows,page,dsa_line);return
                if len(w)!=1:raise CyberError("Usage: !cyber debian [release] [source-package|CVE-ID] [page]")
                q=w[0];isid=bool(CVE_RE.fullmatch(q))
                if not isid and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+.-]{0,79}",q):raise CyberError("Use a Debian source package name or CVE ID")
                data=c.tracker()
                rows=[]
                for pkg,items in (data.items() if isid else [(q.lower(),data.get(q.lower(),{}))]):
                    for ident,relmap in items.items():
                        if isid and ident!=q.upper():continue
                        for rel,record in relmap.items():
                            if rel!=(release or "trixie") and (release or not isid):continue
                            label,fixed,urgency=debian_state(record)
                            rows.append((label,pkg,ident,rel,fixed,urgency))
                rows.sort(key=lambda r:(r[0] in ("VULNERABLE","UNDER INVESTIGATION"),r[2],r[1],r[3]),reverse=True)
                out("Debian","Archive status (not installed version) | "+(release or ("all supported tracker releases" if isid else "trixie")))
                pageout("Package",rows,page,lambda r:(f'{r[1]} | {r[2]} | {r[3]} | {r[0]} | Fixed version: {r[4] if r[4] and r[4]!="0" else "N/A"} | Urgency: {r[5] or "unknown"}',COLORS.get(r[0],"blue")))
                out("Reference",dsa_url(q.upper() if isid else q.lower()));return
            raise CyberError("Unknown command. Use !cyber help.")
        except CyberError as exc:out("Error",str(exc),"red")
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            self.log.warning("CyberWatch command failed (%s).",type(exc).__name__)
            out("Error","Provider returned unexpected data; try again later","red")

    cyber=wrap(cyber,[optional("text","")])
Class=CyberWatch
