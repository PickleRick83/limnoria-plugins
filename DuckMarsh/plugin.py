"""DuckMarsh: original, timed arcade wildlife encounters for Limnoria."""
import threading,time,random,sqlite3,math
from pathlib import Path
from dataclasses import dataclass
from supybot import callbacks,conf,ircdb,ircmsgs,ircutils,world
from supybot.commands import wrap,optional
from .core import (MarshError,Player,SPECIES,SHOP,DAILY,RARITY,encounter,play,buy,equip,unequip,item_key,reload_ammo,clean_gun,refresh_daily,phase_now,fold_irc)
from .routes import endpoint,route_key,parse_groups
from .store import Store

COLORS={"Marsh":"light blue","Catch":"green","Photo":"teal","Rescue":"green","Miss":"orange","Penalty":"red","Escape":"dark gray","Rare":"yellow","Stats":"purple","Shop":"purple","Error":"red","Jam":"orange","Reload":"light blue","Event":"yellow"}
@dataclass
class Session:
    scope:str
    origin:tuple
    next_spawn:float
    active:object=None
    rare_bonus:float=0.0
    lure_used:bool=False

def bound(n,lo,hi):return max(lo,min(hi,int(n)))

def chunks(text,limit=300):
    text=" ".join(str(text).split())
    parts=[]
    while len(text.encode("utf-8"))>limit:
        part=text.encode("utf-8")[:limit].decode("utf-8","ignore")
        if " " in part:part=part[:part.rfind(" ")]
        parts.append(part);text=text[len(part):].lstrip()
    return parts+[text]

def grouped_entries(entries,heading="",limit=265):
    """Keep complete item entries together in bounded IRC payloads."""
    line=heading
    lines=[]
    for entry in entries:
        candidate=line+" | "+entry if line else entry
        if line and len(candidate.encode("utf-8"))>limit:
            lines.append(line);line=entry
        else:line=candidate
    if line:lines.append(line)
    return lines


class DuckMarsh(callbacks.Plugin):
    """Timed arcade marsh encounters, with conservation and player progression."""
    threaded=True
    def __init__(self,irc):
        super().__init__(irc)
        self._lock=threading.RLock()
        self._stop=threading.Event()
        self._sessions={}
        self._cool={}
        self._rng=random.SystemRandom()
        self._store=Store(Path(conf.supybot.directories.data())/"DuckMarsh.sqlite3")
        self._worker=threading.Thread(target=self._loop,name="DuckMarsh-timer",daemon=True)
        self._worker.start()
    def die(self):
        self._stop.set();self._worker.join(timeout=3)
        with self._lock:self._sessions.clear()
        super().die()

    def _route(self,network,channel):
        ep=endpoint(network,channel)
        return parse_groups(self.registryValue("relayGroups")).get(ep,(route_key(ep),ep,frozenset((ep,))))
    @staticmethod
    def _joined(ep):
        for conn in tuple(world.ircs):
            if conn.network.casefold()!=ep[0] or not getattr(conn,"afterConnect",False) or getattr(conn,"zombie",False):continue
            try:
                if conn.nick in conn.state.channels[ep[1]].users:return conn
            except (KeyError,AttributeError,TypeError):pass
        return None
    def _enabled(self,origin):return bool(self.registryValue("enabled",origin[1],origin[0]))
    def _format(self,label,body):
        heading="DuckMarsh "+label.upper()
        if self.registryValue("color"):heading=ircutils.bold(ircutils.mircColor(heading,COLORS.get(label,"blue")))
        return [heading+" | "+line for line in chunks(body)]
    def _emit(self,session,label,body):
        if self._stop.is_set():return
        conn=self._joined(session.origin)
        if conn:
            for line in self._format(label,body):conn.queueMsg(ircmsgs.privmsg(session.origin[1],line))
    def _later(self,session,now):
        origin=session.origin
        mn=bound(self.registryValue("spawnMin",origin[1],origin[0]),15,3600)
        mx=bound(self.registryValue("spawnMax",origin[1],origin[0]),mn,3600)
        session.active=None;session.rare_bonus=0;session.lure_used=False;session.next_spawn=now+self._rng.randint(mn,mx)
    def _emit_art(self,session,body):
        # Exactly one ordinary queued IRC line, with no label or pagination.
        if self._stop.is_set():return
        conn=self._joined(session.origin)
        if conn:conn.queueMsg(ircmsgs.privmsg(session.origin[1],body))

    def _art(self,species):
        trail="¸.·°~°·.¸¸.·°~°·.¸"
        duck="\\_(')>"
        sound="QUACK!"
        bird_color="yellow" if RARITY[species.rarity]>=2 else "light green"
        if species.action=="rescue":
            duck="\\_(•)>";sound="PEEP!";bird_color="yellow"
        elif species.action=="photo":
            if species.name=="Wooden decoy":
                duck="\\_(')>";sound="...";bird_color="brown"
            else:
                duck="\\_(')>";sound="CHIRP!";bird_color="teal"
        if self.registryValue("color"):
            return ircutils.mircColor(trail,"light blue")+" "+ircutils.mircColor(duck,bird_color)+" "+ircutils.bold(ircutils.mircColor(sound,"green"))
        return trail+" "+duck+" "+sound
    def _announce(self,session,seconds):
        self._emit_art(session,self._art(session.active.species))
    def _spawn(self,session,now):
        if session.active:raise MarshError("An encounter is already open.")
        seconds=bound(self.registryValue("encounterSeconds",session.origin[1],session.origin[0]),20,120)
        session.active=encounter(now,seconds,self._rng,session.rare_bonus)
        session.rare_bonus=0;session.lure_used=False
        self._announce(session,seconds)
    def _next_bird(self,session,now):
        e=session.active
        if e and e.remaining:
            seconds=bound(self.registryValue("encounterSeconds",session.origin[1],session.origin[0]),20,120)
            e.species=e.remaining.pop(0);e.launched=now;e.expires=now+seconds
            self._announce(session,seconds)
        else:self._later(session,now)
    def _escape(self,session,now):
        trail="°·.¸¸.·°~°·.¸¸.·°"
        if self.registryValue("color"):trail=ircutils.mircColor(trail,"light blue")
        self._emit_art(session,f"{session.active.species.name} flies away! {trail}")
        self._next_bird(session,now)
    def _tick(self,session,now):
        if session.active:
            if now>=session.active.expires:self._escape(session,now)
        elif now>=session.next_spawn:self._spawn(session,now)
    def _sync(self,now):
        routes=parse_groups(self.registryValue("relayGroups"))
        available={}
        for conn in tuple(world.ircs):
            if not getattr(conn,"afterConnect",False) or getattr(conn,"zombie",False):continue
            for channel in tuple(conn.state.channels):
                ep=endpoint(conn.network,channel)
                scope,origin,_=routes.get(ep,(route_key(ep),ep,frozenset((ep,))))
                if ep==origin and self._enabled(origin) and self._joined(origin):
                    available[scope]=origin
        for scope in list(self._sessions):
            if available.get(scope)!=self._sessions[scope].origin:self._sessions.pop(scope,None)
        for scope,origin in available.items():
            if scope not in self._sessions and len(self._sessions)<32:
                session=Session(scope,origin,now)
                self._later(session,now)
                self._sessions[scope]=session
        for session in list(self._sessions.values()):self._tick(session,now)
        # Bound cooldown memory; all keys expire in seconds.
        for key,due in list(self._cool.items()):
            if due<now-60:self._cool.pop(key,None)
    def _loop(self):
        while not self._stop.wait(1):
            try:
                with self._lock:self._sync(time.monotonic())
            except (MarshError,ValueError,TypeError,KeyError,RuntimeError,sqlite3.Error,OSError) as exc:
                self.log.warning("DuckMarsh scheduler failed (%s).",type(exc).__name__)

    def _ignored(self,irc,msg,members):
        nick=fold_irc(msg.nick or "")
        if not nick or nick==fold_irc(irc.nick):return True
        ignored={fold_irc(x.strip()) for x in self.registryValue("ignoreNicks").split(",") if x.strip()}
        if nick in ignored:return True
        return any(net!=irc.network.casefold() and nick.endswith("|"+net) for net,_ in members)
    def _admin(self,irc,msg,origin):
        if ircdb.checkCapability(msg.prefix,"owner"):return True
        if endpoint(irc.network,msg.channel)!=origin:return False
        try:return irc.state.channels[msg.channel].isOpPlus(msg.nick)
        except (KeyError,AttributeError,TypeError):return False

    def inFilter(self,irc,msg):
        # Scope potentially conflicting commands to enabled game channels.
        # Preserve prefix, hostmask, tags and normal dispatch/auth.
        # !reload PluginName, !owner reload, !config reload and PMs are untouched.
        if msg.command!="PRIVMSG" or len(msg.args)!=2 or not irc.isChannel(msg.args[0]):return msg
        channel,text=msg.args
        try:
            prefixes=conf.get(conf.supybot.reply.whenAddressedBy.chars,channel=channel,network=irc.network)
            if not text or text[0] not in prefixes:return msg
            parts=text[1:].strip().split(None,1)
            if not parts:return msg
            command=parts[0].casefold()
            if command=="reload" and len(parts)==1:replacement="DuckMarsh restock"
            elif command=="inventory":replacement="DuckMarsh marshinventory"+(" "+parts[1] if len(parts)==2 else "")
            else:return msg
            scope,origin,members=self._route(irc.network,channel)
            if not self._enabled(origin) or self._joined(origin) is None or self._ignored(irc,msg,members):return msg
            return ircmsgs.IrcMsg(msg=msg,args=(channel,text[0]+replacement))
        except (MarshError,ValueError,TypeError,KeyError,AttributeError):return msg

    def _lure(self,p,session,key,now,wall):
        if not session or session.active:raise MarshError("Use a lure while waiting for the next encounter.")
        if session.lure_used:raise MarshError("A lure is already active for the next encounter.")
        if wall<p.lure_at:raise MarshError("Your lure is cooling down.")
        item=SHOP.get(key)
        if key not in ("bread","crackers","premiumbait","duckcall","woodendecoy","goldendecoy"):raise MarshError("That item is not a lure.")
        if item.kind=="gear":
            if not p.has(key):raise MarshError("Own and equip that item first.")
        else:
            if not p.inventory.get(key,0):raise MarshError("You do not have that item.")
            p.inventory[key]-=1
        bonus={"bread":.05,"crackers":.15,"premiumbait":.50,"duckcall":.15,"woodendecoy":.25,"goldendecoy":.75}[key]
        session.rare_bonus=bonus;session.lure_used=True
        # No instant or repeated spawn: next arrival remains at least 15s away.
        if session.next_spawn>now+15:session.next_spawn=max(now+15,session.next_spawn-{"bread":10,"crackers":15,"premiumbait":25,"duckcall":20,"woodendecoy":20,"goldendecoy":30}[key])
        p.lure_at=wall+90

    def _dispatch(self,irc,msg,query,forced=None):
        words=(query or "").strip().split()
        cmd=forced if forced is not None else (words.pop(0).casefold() if words else "help")
        notice="--notice" in words
        words=[w for w in words if w!="--notice"]
        def out(label,body,private=False):
            for line in self._format(label,body):
                if notice or private:irc.queueMsg(ircmsgs.notice(msg.nick,line))
                else:irc.reply(line,prefixNick=False,sendImmediately=False)
        if not msg.channel:
            out("Error","Run commands in the destination channel.",True);return
        try:
            if len(query or "")>200:raise MarshError("Command is too long.")
            scope,origin,members=self._route(irc.network,msg.channel)
            if self._ignored(irc,msg,members):return
            key=irc.network.casefold()+":"+fold_irc(msg.nick)
            display=msg.nick+(f"@{irc.network}" if len(members)>1 else "")
            with self._lock:
                now=time.monotonic()
                # Suppress spam rather than producing another reply on cooldown.
                ck=(scope,key)
                if now<self._cool.get(ck,0):return
                self._cool[ck]=now+3
                if forced is None and cmd not in ("help","start","stop","spawn","stats","top","weekly","achievements","status","collection","records","daily","weather","level"):
                    raise MarshError("Use standalone !bang, !photo, !rescue, !reload, !shop or !buy <item>. See !duck help.")
                if cmd=="help":
                    out("Marsh","!duck start/stop/spawn (ops) | status | stats [nick] | top | weekly | achievements | collection | records | daily | weather | level")
                    out("Marsh","Play: !bang !photo !rescue !reload !shop !buy !inventory !equip !unequip !use !balance !clean !call | !shop ammo/guns/gear/bait | QUACK: !bang, PEEP: !rescue, CHIRP or ...: !photo")
                    return
                if cmd in ("start","stop","spawn"):
                    if words:raise MarshError("Use !duck "+cmd)
                    if not self._admin(irc,msg,origin):raise MarshError("Origin channel operator or bot owner required.")
                    if self._joined(origin) is None:raise MarshError("Announcement origin is not connected and joined.")
                    if cmd=="stop":
                        self.setRegistryValue("enabled",False,origin[1],origin[0])
                        self._sessions.pop(scope,None)
                        out("Marsh","Encounters disabled. Player scores and upgrades are saved.");return
                    if cmd=="start":
                        if self._enabled(origin):raise MarshError("The marsh is already enabled.")
                        if len(self._sessions)>=32:raise MarshError("Maximum 32 active marshes.")
                        self.setRegistryValue("enabled",True,origin[1],origin[0])
                        self._sessions[scope]=Session(scope,origin,now+8)
                        out("Marsh","Marsh opened! First encounter in about 8 seconds. Use !duck help.");return
                    if not self._enabled(origin):raise MarshError("Enable the marsh first with !duck start.")
                    if scope not in self._sessions:
                        if len(self._sessions)>=32:raise MarshError("Maximum 32 active marshes.")
                        self._sessions[scope]=Session(scope,origin,now)
                    session=self._sessions[scope]
                    if session.active and now>=session.active.expires:self._later(session,now)
                    self._spawn(session,now);return
                if cmd=="status":
                    session=self._sessions.get(scope)
                    if not self._enabled(origin):out("Marsh","Disabled. An origin channel operator can use !duck start.");return
                    if session and session.active and now<session.active.expires:
                        e=session.active
                        p=self._store.get(scope,key)
                        description=e.species.name if p and p.has("binoculars") else "Duck in flight" if e.species.action=="shoot" else "Duckling needs rescue" if e.species.action=="rescue" else "Photo encounter"
                        out("Marsh",f"{description} | {e.phase}, {e.weather} | {max(0,math.ceil(e.expires-now))}s remaining | {len(e.remaining)+1} birds left");return
                    out("Marsh","Enabled | Waiting for next encounter | Origin: "+origin[0]+" "+origin[1]);return
                if cmd in ("top","weekly"):
                    if words:raise MarshError("Use !duck "+cmd)
                    rows=self._store.top(scope,weekly=cmd=="weekly")
                    out("Stats",("UTC week" if cmd=="weekly" else "All-time")+" | "+(" | ".join(f"{i}. {n}: {p:,}" for i,(n,p) in enumerate(rows,1)) if rows else "No scores yet."));return
                if cmd=="weather":
                    session=self._sessions.get(scope);e=session.active if session else None
                    out("Marsh",f"UTC phase: {phase_now()} | "+(f"Encounter: {e.weather}"+(" | Golden hour bonus active" if e.golden else "") if e else "Weather changes on next spawn."));return
                if cmd in ("stats","achievements","collection","records","daily","level","balance","inventory"):
                    if cmd=="inventory":
                        if words:raise MarshError("Use !inventory to view all items.")
                    elif cmd in ("balance","daily","level"):
                        if words:raise MarshError("No arguments needed.")
                    elif len(words)>1:raise MarshError("Choose at most one nickname.")
                    lookup=key
                    if words and cmd in ("stats","achievements","collection","records"):
                        net,sep,nick=words[0].partition(":")
                        lookup=(net.casefold()+":"+fold_irc(nick)) if sep else irc.network.casefold()+":"+fold_irc(net)
                    p=self._store.get(scope,lookup)
                    if not p:
                        if lookup!=key:out("Stats","No profile yet.");return
                        p=Player(display)
                    if cmd=="achievements":
                        out("Stats",p.display+" | "+(", ".join(p.achievements) if p.achievements else "No achievements yet."));return
                    if cmd=="collection":
                        out("Stats",f"Collection {len(p.collection)}/{len(SPECIES)} | "+(" | ".join(f"{name}: {n}" for name,n in sorted(p.collection.items())) or "No discoveries yet."));return
                    if cmd=="records":
                        attempts=p.hits+p.misses+p.penalties
                        out("Stats",f"{p.display} | Accuracy: {100*p.hits/max(1,attempts):.1f}% | Fastest catch: {p.fastest_ms/1000:.2f}s" if p.fastest_ms else f"{p.display} | Accuracy: {100*p.hits/max(1,attempts):.1f}% | Fastest: —")
                        out("Stats",f"Best streak {p.best} | Rarest: {p.rarest or 'none'} | Jams: {p.jams}");return
                    if cmd=="daily":
                        refresh_daily(p)
                        out("Stats",f"UTC daily {p.daily_date} | "+" | ".join(f"{a}: {p.daily_counts.get(a,0)}/{v[0]}"+(" DONE" if a in p.daily_claimed else f" (+{v[1]}XP/{v[2]}c)") for a,v in DAILY.items()));return
                    if cmd in ("balance","level"):
                        out("Stats",f"{p.display} | Level {p.level} | XP {p.points:,} | Coins {p.coins:,} | Next level at {p.level*1000:,} XP"+(" | ELITE" if p.level>=50 else ""));return
                    if cmd=="inventory":
                        entries=[f"{k} x{v}" for k,v in sorted(p.inventory.items()) if v>0]+[k+(" [equipped]" if p.has(k) else "") for k in sorted(p.owned)]
                        heading=f"Loaded {p.loaded_type} {p.ammo}/{p.capacity} | Selected {p.selected_ammo} | Condition {p.condition}%"
                        for line in grouped_entries(entries or ["Empty"],heading):out("Stats",line)
                        return
                    out("Stats",f"{p.display} | Lvl {p.level} | {p.points:,} XP | {p.coins:,} coins | Ammo {p.ammo}/{p.capacity} | Catches {p.hits} | Misses {p.misses} | Photos {p.photos} | Rescues {p.rescues} | Penalties {p.penalties} | Best streak {p.best}");return
                if cmd=="shop":
                    if not words:out("Shop","Categories: !shop ammo | !shop guns | !shop gear | !shop bait | !buy <item> [quantity] | Equipment auto-equips.");return
                    if len(words)!=1 or words[0].casefold() not in ("ammo","guns","gear","bait"):raise MarshError("Use !shop ammo/guns/gear/bait.")
                    category=words[0].casefold()
                    entries=[f"{k}: {v.cost}c L{v.level} ({v.effect})" for k,v in SHOP.items() if v.category==category]
                    heading=category.upper()+(" (6 rounds/pack)" if category=="ammo" else "")
                    for line in grouped_entries(entries,heading):out("Shop",line)
                    return
                if cmd not in ("shoot","photo","rescue","reload","buy","equip","unequip","use","clean","call"):raise MarshError("Unknown command. Use !duck help.")
                if not self._enabled(origin):raise MarshError("The marsh is not enabled here.")
                p=self._store.get(scope,key) or Player(display);p.display=display
                if cmd=="buy":
                    if len(words) not in (1,2) or (len(words)==2 and (not words[1].isdigit() or len(words[1])>2)):raise MarshError("Use !buy <item> [quantity].")
                    item,v,price,n=buy(p,words[0],int(words[1]) if len(words)==2 else 1)
                    self._store.save(scope,key,p)
                    out("Shop",f"{display} bought {v.name}"+(f" x{n}" if v.kind!="gear" else "")+f" for {price} coins"+(" and equipped it" if v.kind=="gear" else "; selected for next reload" if v.kind=="ammo" else "; added to inventory")+f" | Balance: {p.coins}");return
                if cmd in ("equip","unequip"):
                    if len(words)!=1:raise MarshError(f"Use !{cmd} <item>.")
                    (equip if cmd=="equip" else unequip)(p,words[0]);self._store.save(scope,key,p)
                    out("Shop",f"{display} {'equipped' if cmd=='equip' else 'unequipped'} {item_key(words[0])}.");return
                session=self._sessions.get(scope)
                if cmd in ("use","call","clean"):
                    if cmd=="use" and len(words)!=1:raise MarshError("Use !use <item>.")
                    if cmd!="use" and words:raise MarshError(f"Use !{cmd}.")
                    item=item_key(words[0]) if words else "duckcall" if cmd=="call" else "cleaningkit"
                    if cmd=="clean" or item=="cleaningkit":
                        clean_gun(p,kit=(cmd=="use" or bool(p.inventory.get("cleaningkit",0))))
                        self._store.save(scope,key,p);self._cool[ck]=now+8
                        out("Marsh",f"{display} cleaned arcade equipment | Condition {p.condition}% | Ready in 8s.");return
                    self._lure(p,session,item,now,time.time())
                    self._store.save(scope,key,p)
                    out("Marsh",f"{display} used {SHOP[item].name}. Next encounter has a lure bonus.");return
                if words:raise MarshError("Use !"+{"shoot":"bang","reload":"reload"}.get(cmd,cmd)+".")
                if cmd=="reload":
                    n=reload_ammo(p,time.time());self._store.save(scope,key,p);self._cool[ck]=now+8
                    out("Reload",f"{display} loaded {n} {p.loaded_type} rounds | Ammo {p.ammo}/{p.capacity} | Reserve {p.inventory.get(p.loaded_type,0)} | Ready in 8s.");return
                if not session or not session.active or now>=session.active.expires:
                    if session and session.active:self._tick(session,now)
                    raise MarshError("No active encounter. Wait for the next arrival.")
                result=play(p,session.active,cmd,now,self._rng)
                self._store.save(scope,key,p,result.score)
                self._emit(session,result.label,result.message)
                if result.resolved:self._next_bird(session,now)
                elif result.escaped:self._escape(session,now)
        except MarshError as exc:out("Error",str(exc),True)
        except (ValueError,TypeError,KeyError,sqlite3.Error,OSError) as exc:
            self.log.warning("DuckMarsh command failed (%s).",type(exc).__name__)
            out("Error","Unable to complete the command; check configuration.",True)
    def duck(self,irc,msg,args,query):
        """[start|stop|spawn|stats|top|weekly|achievements|status|help|collection|records|daily|weather|level]

        Manage marshes or view player statistics. See !duck help for gameplay commands.
        """
        self._dispatch(irc,msg,query)
    duck=wrap(duck,[optional("text","")])

    def bang(self,irc,msg,args,query):
        """takes no arguments

        Attempt to catch the current duck using one arcade token.
        """
        self._dispatch(irc,msg,query,"shoot")
    bang=wrap(bang,[optional("text","")])

    def photo(self,irc,msg,args,query):
        """takes no arguments

        Photograph the current visitor or decoy.
        """
        self._dispatch(irc,msg,query,"photo")
    photo=wrap(photo,[optional("text","")])

    def rescue(self,irc,msg,args,query):
        """takes no arguments

        Rescue a stranded duckling.
        """
        self._dispatch(irc,msg,query,"rescue")
    rescue=wrap(rescue,[optional("text","")])

    def restock(self,irc,msg,args,query):
        """takes no arguments

        Replenish arcade tokens. Does not conflict with Limnoria's reload command.
        """
        self._dispatch(irc,msg,query,"reload")
    restock=wrap(restock,[optional("text","")])

    def shop(self,irc,msg,args,query):
        """[ammo|guns|gear|bait] [--notice]

        Browse virtual upgrade categories and prices.
        """
        self._dispatch(irc,msg,query,"shop")
    shop=wrap(shop,[optional("text","")])

    def buy(self,irc,msg,args,query):
        """<item> [quantity]

        Buy a virtual upgrade with earned game coins.
        """
        self._dispatch(irc,msg,query,"buy")
    buy=wrap(buy,[optional("text","")])

    def marshinventory(self,irc,msg,args,query):
        """View full inventory."""
        self._dispatch(irc,msg,query,"inventory")
    marshinventory=wrap(marshinventory,[optional("text","")])

    def equip(self,irc,msg,args,query):
        """Equip an owned item."""
        self._dispatch(irc,msg,query,"equip")
    equip=wrap(equip,[optional("text","")])

    def unequip(self,irc,msg,args,query):
        """Unequip an item."""
        self._dispatch(irc,msg,query,"unequip")
    unequip=wrap(unequip,[optional("text","")])

    def use(self,irc,msg,args,query):
        """Use an owned consumable or lure."""
        self._dispatch(irc,msg,query,"use")
    use=wrap(use,[optional("text","")])

    def balance(self,irc,msg,args,query):
        """Show XP and coins."""
        self._dispatch(irc,msg,query,"balance")
    balance=wrap(balance,[optional("text","")])

    def clean(self,irc,msg,args,query):
        """Clear a jam and restore condition."""
        self._dispatch(irc,msg,query,"clean")
    clean=wrap(clean,[optional("text","")])

    def call(self,irc,msg,args,query):
        """Activate your equipped duck call."""
        self._dispatch(irc,msg,query,"call")
    call=wrap(call,[optional("text","")])

Class=DuckMarsh
