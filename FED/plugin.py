"""Limnoria FED plugin: Treasury fiscal data, not Federal Reserve policy rates."""
import threading
from supybot import callbacks,ircutils
from supybot.commands import wrap,optional
from .client import Treasury,FedError,money,pct,needed,fmt_balance,clean,dec

class FED(callbacks.Plugin):
    """U.S. Treasury debt, budget, daily cash and securities statistics."""
    threaded=True
    def __init__(self,irc):
        super().__init__(irc)
        self._lock=threading.RLock()
        self._client=None

    def _api(self):
        ttl=max(0,min(86400,self.registryValue("cacheSeconds")))
        with self._lock:
            if self._client is None or self._client.ttl!=ttl:
                self._client=Treasury(ttl)
            return self._client

    def _reply(self,irc,category,text):
        irc.reply(ircutils.bold(ircutils.mircColor("FED "+category,"blue"))+" | "+text,prefixNick=False)

    def _balance(self,amount):
        return ircutils.bold(ircutils.mircColor(fmt_balance(amount),"red" if amount<0 else "green" if amount>0 else "blue"))

    def _debt_line(self,irc,row,exact=False):
        self._reply(irc,"Debt",f"Total: {ircutils.bold(money(row.get('tot_pub_debt_out_amt'),exact))} | Public: {money(row.get('debt_held_public_amt'),exact)} | Intragov: {money(row.get('intragov_hold_amt'),exact)} | {row['record_date']}")

    def _budget_line(self,irc,data,ytd=False):
        d,fy,r,o,bal=data
        period=f"FY {fy} through {d[:7]}" if ytd else d[:7]
        self._reply(irc,"Budget" if not ytd else "FYTD",f"Receipts: {money(r)} | Outlays: {money(o)} | {self._balance(bal)} | {period}")

    def fed(self,irc,msg,args,query):
        """[command] [date or month]

        U.S. Treasury fiscal data. Use fed help for supported commands.
        """
        words=(query or "").strip().split()
        cmd=words.pop(0).lower() if words else "summary"
        try:
            if cmd in ("help","list"):
                self._reply(irc,"Help","summary, debt [exact] [YYYY-MM-DD], public, intragov, change, debtlimit, history, budget, revenue [top], spending [top], deficit, ytd")
                self._reply(irc,"Help","cash, deposits, withdrawals, refunds, taxes, rates, interest, auctions, upcoming, securities, exchange <country>, status | https://fiscaldata.treasury.gov/")
                return
            c=self._api()
            if cmd=="status":
                if words:raise FedError("Usage: fed status")
                rows=c.query("debt",{"sort":"-record_date","page[size]":1},fresh=True)["data"]
                if not rows:raise FedError("Treasury API returned no debt observation.")
                d=rows[0]["record_date"]
                self._reply(irc,"API",ircutils.bold(ircutils.mircColor("Operational","green"))+" | U.S. Treasury Fiscal Data | Debt report: "+d)
                return
            if cmd=="summary":
                if words:raise FedError("Usage: fed summary")
                try:self._debt_line(irc,c.debt()[0])
                except FedError:self._reply(irc,"Debt","Temporarily unavailable")
                try:self._budget_line(irc,c.budget())
                except FedError:self._reply(irc,"Budget","Temporarily unavailable")
                try:
                    d,n=c.cash("cash")
                    self._reply(irc,"Cash",f"Treasury General Account: {money(n)} | {d}")
                except FedError:self._reply(irc,"Cash","Temporarily unavailable")
                return
            if cmd=="exchange":
                if not words:raise FedError("Usage: fed exchange <country>")
                row=c.exchange(" ".join(words))
                self._reply(irc,"Exchange",f"{clean(row.get('country_currency_desc'))}: {clean(row.get('exchange_rate'))} per USD | Reporting rate (not spot FX) | {row.get('record_date')} | Effective {clean(row.get('effective_date'))}")
                return
            if cmd in ("debt","public","intragov"):
                exact=bool(cmd=="debt" and words and words[0].lower()=="exact")
                if exact:words.pop(0)
                if len(words)>1:raise FedError("Usage: fed debt [exact] [YYYY-MM-DD]")
                row=c.debt(words[0] if words else None)[0]
                if cmd=="debt":self._debt_line(irc,row,exact)
                else:
                    label,field=("Debt held by the public","debt_held_public_amt") if cmd=="public" else ("Intragovernmental holdings","intragov_hold_amt")
                    self._reply(irc,"Debt",f"{label}: {ircutils.bold(money(row.get(field)))} | {row['record_date']}")
                return
            if cmd in ("history","change"):
                if words:raise FedError(f"Usage: fed {cmd}")
                rows=c.debt(count=3 if cmd=="history" else 2)
                if cmd=="history":
                    self._reply(irc,"Debt history"," | ".join(f"{r['record_date']}: {money(r.get('tot_pub_debt_out_amt'))}" for r in rows))
                else:
                    if len(rows)<2:raise FedError("Two debt observations are required.")
                    current,previous=rows[:2]
                    delta=needed(current.get("tot_pub_debt_out_amt"),"Debt")-needed(previous.get("tot_pub_debt_out_amt"),"Previous debt")
                    amount=("+" if delta>0 else "")+money(delta)
                    self._reply(irc,"Debt change",f"{ircutils.bold(ircutils.mircColor(amount,'red' if delta>0 else 'green' if delta<0 else 'blue'))} | {previous['record_date']} to {current['record_date']} | Total public debt outstanding")
                return
            if cmd in ("spending","revenue") and words and words[0].lower()=="top":
                words.pop(0)
                if len(words)>1:raise FedError(f"Usage: fed {cmd} top [YYYY-MM]")
                d,items=c.top(cmd,words[0] if words else None)
                for i in range(0,len(items),3):
                    self._reply(irc,cmd.capitalize()+" top",d[:7]+" | "+" | ".join(f"{label}: {money(n)}" for label,n in items[i:i+3]))
                return
            if cmd in ("auctions","upcoming"):
                if words:raise FedError(f"Usage: fed {cmd}")
                for r in c.auctions(cmd=="upcoming"):
                    label=clean(r.get("security_desc"))
                    info=f"{label} | Auction: {r.get('comp_auction_close_date')} | Offering: {money(r.get('offering_amt'))}"
                    if cmd=="auctions":
                        if dec(r.get("high_yield")) is not None:info+=" | High yield: "+pct(r["high_yield"])
                        elif dec(r.get("high_discnt_margin")) is not None:info+=" | High discount margin: "+pct(r["high_discnt_margin"])
                        elif dec(r.get("high_rate")) is not None:info+=" | High discount rate: "+pct(r["high_rate"])
                        if dec(r.get("investment_rate")) is not None:info+=" | Investment rate: "+pct(r["investment_rate"])
                        if dec(r.get("bid_to_cover_ratio")) is not None:info+=" | Bid/cover: "+clean(r["bid_to_cover_ratio"])
                    self._reply(irc,"Upcoming auction" if cmd=="upcoming" else "Auction result",info)
                return
            if len(words)>1:raise FedError("Use fed help for command syntax.")
            period=words[0] if words else None
            if cmd in ("budget","revenue","spending","deficit","ytd"):
                data=c.budget(period,cmd=="ytd")
                d,fy,r,o,bal=data
                if cmd in ("budget","ytd"):self._budget_line(irc,data,cmd=="ytd")
                else:self._reply(irc,"Budget",(f"Receipts: {money(r)}" if cmd=="revenue" else f"Outlays: {money(o)}" if cmd=="spending" else self._balance(bal))+" | "+d[:7])
            elif cmd in ("cash","deposits","withdrawals"):
                d,n=c.cash(cmd,period)
                self._reply(irc,"Daily Treasury",f"{ {'cash':'TGA closing balance','deposits':'TGA deposits','withdrawals':'TGA withdrawals'}[cmd] }: {money(n)} | {d}")
            elif cmd=="debtlimit":
                d,limit,subject,headroom=c.limit(period)
                self._reply(irc,"Debt limit",f"Statutory limit: {money(limit)} | Subject to limit (calculated): {money(subject)} | Difference: {money(headroom)} | {d} | Rounded DTS balances")
            elif cmd in ("taxes","refunds"):
                d,t,m,y=getattr(c,cmd)(period)
                label="Reported tax-deposit categories (excludes customs)" if cmd=="taxes" else "Business and individual refunds"
                self._reply(irc,"Daily Treasury",f"{label}: {money(t)} | MTD: {money(m)} | FYTD: {money(y)} | {d}")
            elif cmd=="rates":
                d,items=c.rates(period)
                self._reply(irc,"Average rates"," | ".join(f"{label.replace('Treasury ','')}: {pct(rate)}" for label,rate in items)+" | "+d)
            elif cmd=="interest":
                d,month,ytd=c.interest(period)
                self._reply(irc,"Interest expense",f"Reported line items: {money(month)} | FYTD: {money(ytd)} | {d[:7]}")
            elif cmd=="securities":
                d,items=c.securities(period)
                for i in range(0,len(items),3):
                    self._reply(irc,"Securities",d[:7]+" | "+" | ".join(f"{label}: {money(amount)}" for label,amount in items[i:i+3]))
            else:raise FedError("Unknown FED command. Use fed help.")
        except FedError as e:
            irc.error(str(e),Raise=False)
    fed=wrap(fed,[optional("text","")])

Class=FED
