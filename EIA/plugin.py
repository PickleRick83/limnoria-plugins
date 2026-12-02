import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from supybot import callbacks, conf, ircutils
from supybot.commands import wrap, optional
from .client import (Client, EIAError, PETROLEUM, WEEKLY, ALIASES, SECTORS, state_code,
                     observation, clean, period_params)
from .jodi import JodiClient
from .grid_client import GridClient

class EIA(callbacks.Plugin):
    """Petroleum and electricity statistics from the U.S. EIA."""
    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.RLock()
        self._client = None
        self._jodi = JodiClient()
        self._grid = GridClient(conf.supybot.directories.data())

    def _api(self):
        key = os.environ.get("EIA_API_KEY","").strip()
        if not key:
            try:
                path = os.path.join(conf.supybot.directories.data(), "eia-api.key")
                with open(path, encoding="utf-8") as f:
                    key=f.read(1024).strip()
            except OSError:
                pass
        if not key:
            raise EIAError("EIA API key not configured. Ask the bot administrator.")
        ttl=max(0,min(86400,self.registryValue("cacheSeconds")))
        with self._lock:
            if self._client is None or self._client.key != key or self._client.ttl != ttl:
                self._client=Client(key,ttl)
            return self._client

    def _reply(self,irc,category,text):
        irc.reply(ircutils.bold(ircutils.mircColor("EIA "+category,"blue"))+" | "+text, prefixNick=False)

    def _error(self,irc,e):
        irc.error(str(e),Raise=False)

    def eia(self,irc,msg,args,query):
        """[help|status]

        Show available energy commands or verify EIA API connectivity.
        """
        query=(query or "help").strip().lower()
        if query=="status":
            try:
                c=self._api()
                c.get("electricity/retail-sales")
                self._reply(irc,"API",ircutils.bold(ircutils.mircColor("Operational","green"))+" | API v2")
            except EIAError as e:
                self._error(irc,e)
        else:
            self._reply(irc,"Help","!petro help | !electric help | !grid help | !eia status | https://www.eia.gov/opendata/")
    eia=wrap(eia,[optional("text","")])

    def petro(self,irc,msg,args,query):
        """[metric] [YYYY-MM or YYYY]

        U.S. crude production, reserves, trade, petroleum consumption and stocks.
        """
        parts=(query or "").lower().split() or ["summary"]
        cmd=ALIASES.get(parts[0],parts[0])
        try:
            if cmd in ("help","list"):
                self._reply(irc,"Petroleum","summary, reserves, production, rate, consumption, sales, imports, exports, trade, refinery, stocks, spr, gasoline, history <metric>, weekly [metric], world <country> [YYYY-MM]")
                return
            if cmd=="weekly":
                if len(parts)>2:
                    raise EIAError("Usage: petro weekly [production|imports|exports|stocks|spr]")
                metric=ALIASES.get(parts[1],parts[1]) if len(parts)==2 else "summary"
                if metric=="rate":
                    metric="production"
                if metric in ("help","list"):
                    self._reply(irc,"Petroleum","Weekly metrics: summary, production, imports, exports, stocks, spr")
                    return
                if metric!="summary" and metric not in WEEKLY:
                    raise EIAError("Unknown weekly petroleum metric. Use petro weekly help.")
                c=self._api()
                if metric!="summary":
                    self._reply(irc,"Petroleum weekly",c.weekly(metric))
                    return
                def get_weekly(m):
                    try:
                        return c.weekly(m)
                    except EIAError:
                        return WEEKLY[m][1]+": temporarily unavailable"
                with ThreadPoolExecutor(max_workers=2) as pool:
                    results=list(pool.map(get_weekly,WEEKLY))
                for i in range(0,len(results),2):
                    self._reply(irc,"Petroleum weekly"," | ".join(results[i:i+2]))
                return
            if cmd=="world":
                words=parts[1:]
                if not words or words[0] in ("help","list"):
                    self._reply(irc,"Petroleum","World crude: !petro world Canada [YYYY-MM] or ISO country code e.g. SA | JODI-Oil World Database: https://www.jodidata.org/oil/")
                    return
                period=words.pop() if words and re.fullmatch(r"[0-9]{4}-[0-9]{2}",words[-1]) else None
                code,selected,items=self._jodi.summary(" ".join(words),period)
                for i in range(0,len(items),3):
                    irc.reply(ircutils.bold(ircutils.mircColor("JODI Oil "+code,"blue"))+" | "+selected+" | "+" | ".join(items[i:i+3]),prefixNick=False)
                return
            if cmd=="history":
                if len(parts)!=2 or ALIASES.get(parts[1],parts[1]) not in PETROLEUM:
                    raise EIAError("Usage: petro history <metric>")
                metric=ALIASES.get(parts[1],parts[1])
                self._reply(irc,"Petroleum",self._api().petroleum(metric,count=3))
                return
            if len(parts)>2:
                raise EIAError("Usage: petro <metric> [YYYY-MM or YYYY]")
            period=parts[1] if len(parts)==2 else None
            if cmd not in PETROLEUM and cmd not in ("summary","trade"):
                raise EIAError("Unknown petroleum metric. Use petro help.")
            c=self._api()
            if cmd in ("summary","trade"):
                period_params(period)
                metrics=("production","imports","exports","refinery","consumption","stocks","spr") if cmd=="summary" else ("imports","exports")
                def get(metric):
                    try:
                        return c.petroleum(metric,period)
                    except EIAError as e:
                        return PETROLEUM[metric][1]+": unavailable ("+str(e)+")"
                with ThreadPoolExecutor(max_workers=2) as pool:
                    results=list(pool.map(get,metrics))
                # Split summary into bounded IRC messages; each carries its own period.
                for i in range(0,len(results),3):
                    self._reply(irc,"Petroleum"," | ".join(results[i:i+3]))
            else:
                self._reply(irc,"Petroleum",c.petroleum(cmd,period))
        except EIAError as e:
            self._error(irc,e)
    petro=wrap(petro,[optional("text","")])

    def electric(self,irc,msg,args,query):
        """[metric] [state] [sector] [period]

        Electricity retail sales, prices, capacity, generation and state profiles.
        """
        parts=(query or "").lower().split() or ["summary"]
        cmd=parts.pop(0)
        try:
            if cmd in ("help","list"):
                self._reply(irc,"Electricity","summary, sales, retail, price, revenue, customers [state] [sector] [YYYY-MM] | generation [state] [YYYY-MM] | capacity, state [state] [YYYY]")
                return
            cmd={"capability":"capacity","cap":"capacity","profile":"state","gen":"generation"}.get(cmd,cmd)
            if cmd not in ("summary","sales","retail","price","revenue","customers","generation","capacity","state"):
                raise EIAError("Unknown electricity metric. Use electric help.")
            state=state_code(parts.pop(0)) if parts and not parts[0][0].isdigit() else "US"
            sector="ALL"
            if cmd in ("summary","sales","retail","price","revenue","customers") and parts and parts[0] in SECTORS:
                sector=SECTORS[parts.pop(0)]
            if len(parts)>1:
                raise EIAError("Usage: electric <metric> [state] [sector] [period]")
            period=parts[0] if parts else None
            c=self._api()
            if cmd in ("capacity","state"):
                if cmd=="capacity":
                    row,field=c.capacity(state,period)
                    self._reply(irc,"Electricity "+state,"Net summer capacity: "+observation(row,field,"megawatts"))
                    return
                try:
                    profile=c.state_profile(state,period)
                except EIAError as exc:
                    if not exc.temporary:
                        raise
                    if period:
                        # Keep an explicit annual request annual. A standalone
                        # annual price series can still be available when the
                        # annual profile route is down.
                        rows=c.series(f"ELEC.PRICE.{state}-ALL.A",period,annual=True)
                        row=next((r for r in rows if r.get("price") is not None),None)
                        if row is None:
                            raise exc
                        self._reply(irc,"Electricity "+state,"Annual state profile unavailable | Annual retail price: "+observation(row,"price","cents/kWh")+" | Capacity, generation, sales and prime source unavailable")
                        return
                    # Use monthly observations only if no specific annual period
                    # was requested. Keep the reporting basis explicit.
                    row=c.retail(state,"ALL",fields=["sales","price"])
                    self._reply(irc,"Electricity "+state,"Annual state profile unavailable | Monthly fallback | Sales: "+("temporarily unavailable" if "sales" in row.get("_unavailable",[]) else observation(row,"sales","million kWh"))+" | Price: "+("temporarily unavailable" if "price" in row.get("_unavailable",[]) else observation(row,"price","cents/kWh")))
                    try:
                        self._reply(irc,"Electricity "+state,"Net generation: "+observation(c.generation(state),"generation","thousand MWh")+" | Annual capacity unavailable")
                    except EIAError:
                        self._reply(irc,"Electricity "+state,"Generation and annual capacity temporarily unavailable")
                    return
                roles=["capacity","generation","sales","price","source"]
                out=[]
                for role in roles:
                    if role not in profile:
                        continue
                    row,field=profile[role]
                    value=(clean(row.get(field))+" ("+clean(row.get("period"))+")") if role=="source" else observation(row,field)
                    out.append(role.capitalize()+": "+value)
                self._reply(irc,"Electricity "+state," | ".join(out))
            elif cmd=="generation":
                self._reply(irc,"Electricity "+state,"Net generation: "+observation(c.generation(state,period),"generation","thousand MWh"))
            else:
                fields=["sales","price","revenue","customers"] if cmd in ("summary","retail") else [cmd]
                row=c.retail(state,sector,period,fields)
                units={"sales":"million kWh","price":"cents/kWh","revenue":"million dollars","customers":"customers"}
                self._reply(irc,"Electricity "+state+" "+sector," | ".join(f.capitalize()+": "+("temporarily unavailable" if f in row.get("_unavailable",[]) else observation(row,f,units[f])) for f in fields))
        except EIAError as e:
            self._error(irc,e)
    electric=wrap(electric,[optional("text","")])

    def grid(self,irc,msg,args,query):
        """[region] or <demand|fuelmix|forecast|price> <region>

        Grid operator demand, fuel mix, forecasts and PJM wholesale price.
        """
        parts=(query or "").lower().split() or ["help"]
        try:
            if parts[0] in ("help","list"):
                irc.reply("Grid Status | grid <region> | grid demand <region> | grid fuelmix <region> | grid forecast <region> | grid price pjm | grid regions",prefixNick=False)
                return
            if parts[0]=="regions":
                irc.reply("Grid regions | ERCOT, CAISO, PJM, MISO, NYISO, ISO-NE, SPP | Data availability varies by operator; PJM requires its own key.",prefixNick=False)
                return
            if len(parts)==1:
                action,region="summary",parts[0]
            elif len(parts)==2:
                action,region=parts
            else:
                raise EIAError("Usage: grid <region> or grid <metric> <region>")
            region,lines=self._grid.query(action,region)
            for line in lines:
                irc.reply(ircutils.bold(ircutils.mircColor("Grid "+region.upper(),"blue"))+" | "+line,prefixNick=False)
        except EIAError as e:
            self._error(irc,e)
    grid=wrap(grid,[optional("text","")])

Class=EIA
