"""Read-only U.S. Treasury Fiscal Data client, standard library only."""
import calendar
import json
import re
import threading
import time
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from zoneinfo import ZoneInfo
from datetime import datetime

BASE="https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
ROUTES={
 "debt":"v2/accounting/od/debt_to_penny",
 "budget":"v1/accounting/mts/mts_table_2",
 "categories":"v1/accounting/mts/mts_table_3",
 "cash":"v1/accounting/dts/operating_cash_balance",
 "limit":"v1/accounting/dts/debt_subject_to_limit",
 "flow":"v1/accounting/dts/deposits_withdrawals_operating_cash",
 "refunds":"v1/accounting/dts/income_tax_refunds_issued",
 "rates":"v2/accounting/od/avg_interest_rates",
 "interest":"v2/accounting/od/interest_expense",
 "securities":"v1/debt/mspd/mspd_table_1",
 "auctions":"v1/accounting/od/treasury_securities_auctions_v2",
 "exchange":"v1/accounting/od/rates_of_exchange",
}
MILLION=Decimal(1_000_000)
class FedError(Exception):
    pass

def dec(value):
    try:
        d=Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation,ValueError,TypeError):
        return None

def needed(value,name):
    n=dec(value)
    if n is None:
        raise FedError(f"{name} is not reported.")
    return n

def money(value,exact=False):
    d=dec(value)
    if d is None:return "not reported"
    sign="-" if d<0 else ""
    d=abs(d)
    if exact:return f"{sign}${d:,.2f}"
    for factor,suffix,places in ((Decimal(10)**12,"T",3),(Decimal(10)**9,"B",2),(MILLION,"M",2),(Decimal(1000),"K",2)):
        if d>=factor:return f"{sign}${d/factor:,.{places}f}{suffix}"
    return f"{sign}${d:,.2f}"

def pct(value):
    n=dec(value)
    return "not reported" if n is None else f"{n:f}%"

def clean(value):
    return " ".join(str(value or "").split()) if value not in (None,"null") else "not reported"

def daily(period):
    if not period:return None
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",period):raise ValueError
        return date.fromisoformat(period).isoformat()
    except ValueError:raise FedError("Use a reporting date in YYYY-MM-DD format.") from None

def monthly(period):
    if not period:return None
    try:
        if not re.fullmatch(r"\d{4}-\d{2}",period):raise ValueError
        y,m=map(int,period.split("-"))
        return date(y,m,calendar.monthrange(y,m)[1]).isoformat()
    except (ValueError,calendar.IllegalMonthError):raise FedError("Use a reporting month in YYYY-MM format.") from None

def exact_row(rows,field,label):
    found=[r for r in rows if str(r.get(field,"")).strip().casefold()==label.casefold()]
    if len(found)!=1:
        raise FedError(f"Expected one reported {label} row; data unavailable.")
    return found[0]

def total(rows,field):
    if not rows:raise FedError("No applicable observations returned.")
    return sum((needed(r.get(field),field) for r in rows),Decimal(0))

def fmt_balance(value):
    d=needed(value,"Budget balance")
    return ("Deficit: "+money(-d)) if d<0 else ("Surplus: "+money(d)) if d>0 else "Balanced: $0.00"

class Treasury:
    def __init__(self,ttl=900,opener=urlopen):
        self.ttl=ttl
        self.opener=opener
        self.cache={}
        self.lock=threading.RLock()
    def query(self,route,params=None,fresh=False):
        if route not in ROUTES:raise FedError("Unknown Treasury dataset.")
        q=dict(params or {})
        q.setdefault("page[size]",100)
        q.setdefault("page[number]",1)
        if not 1<=int(q["page[size]"])<=500 or not 1<=int(q["page[number]"])<=4:
            raise FedError("Request outside pagination bounds.")
        query=urlencode(q)
        ck=(route,query)
        with self.lock:
            hit=self.cache.get(ck)
            if not fresh and hit and time.monotonic()-hit[0]<self.ttl:return hit[1]
        request=Request(BASE+ROUTES[route]+"?"+query,headers={"Accept":"application/json","User-Agent":"Limnoria-FED/1.0.0"})
        for attempt in range(2):
            try:
                with self.opener(request,timeout=12) as r:raw=r.read(4_000_001)
                if len(raw)>4_000_000:raise FedError("Treasury response too large.")
                data=json.loads(raw)
                break
            except HTTPError as e:
                if e.code in (502,503,504) and attempt==0:continue
                raise FedError(f"Treasury API HTTP {e.code}; try again later.") from None
            except (URLError,OSError,ValueError):
                raise FedError("Treasury API unavailable or invalid response.") from None
        if not isinstance(data,dict) or not isinstance(data.get("data"),list) or not all(isinstance(r,dict) for r in data["data"]):
            raise FedError("Treasury API did not return a data table.")
        with self.lock:
            if len(self.cache)>=128:self.cache.pop(next(iter(self.cache)))
            self.cache[ck]=(time.monotonic(),data)
        return data
    def rows(self,route,params=None):
        return self.query(route,params)["data"]
    def report(self,route,period=None):
        """Fetch a complete single dated report, never aggregate across dates."""
        if not period:
            first=self.rows(route,{"sort":"-record_date","page[size]":1})
            if not first:raise FedError("No Treasury observations returned.")
            period=first[0].get("record_date")
        period=daily(period)
        if not period:raise FedError("Reporting date missing.")
        q={"filter":"record_date:eq:"+period,"page[size]":500}
        page=self.query(route,q)
        rows=list(page["data"])
        try:pages=int(page.get("meta",{}).get("total-pages",1))
        except (ValueError,TypeError):raise FedError("Invalid Treasury pagination.") from None
        if pages>4:raise FedError("Report exceeds bounded query size.")
        for i in range(2,pages+1):
            rows.extend(self.rows(route,{**q,"page[number]":i}))
        if not rows or any(r.get("record_date")!=period for r in rows):
            raise FedError("No exact report available for "+period+".")
        expected=page.get("meta",{}).get("total-count")
        if expected is not None:
            try: count=int(expected)
            except (ValueError,TypeError):raise FedError("Invalid Treasury record count.") from None
            if count!=len(rows):raise FedError("Incomplete Treasury report.")
        return period,rows
    def debt(self,period=None,count=1):
        q={"sort":"-record_date","page[size]":count}
        if period:q["filter"]="record_date:eq:"+daily(period)
        rows=self.rows("debt",q)
        if period:rows=[r for r in rows if r.get("record_date")==period]
        if not rows:raise FedError("No debt observation for the requested date.")
        return sorted(rows,key=lambda r:r["record_date"],reverse=True)
    def budget(self,period=None,ytd=False):
        d,rows=self.report("budget",monthly(period))
        f="current_fytd_budget_amt" if ytd else "current_month_budget_amt"
        a=exact_row(rows,"classification_desc","Total Receipts")
        b=exact_row(rows,"classification_desc","Total Outlays")
        c=exact_row(rows,"classification_desc","Total Surplus (+) or Deficit (-)")
        r=needed(a.get(f),"Receipts");o=needed(b.get(f),"Outlays");bal=needed(c.get(f),"Budget balance")
        # Actual-dollar API fields reconcile directly; published report display may be in millions.
        if abs((r-o)-bal)>Decimal("1"):raise FedError("Treasury budget totals do not reconcile.")
        return d,a.get("record_fiscal_year"),r,o,bal
    def top(self,kind,period=None):
        d,rows=self.report("categories",monthly(period))
        root=exact_row(rows,"classification_desc","Budget Receipts" if kind=="revenue" else "Budget Outlays")
        children={}
        for r in rows:children.setdefault(r.get("parent_id"),[]).append(r)
        def amount(r,depth=0):
            if depth>8:raise FedError("Unexpected Treasury hierarchy.")
            if r.get("data_type_cd")=="T":return None
            n=dec(r.get("current_month_rcpt_outly_amt"))
            if n is not None:return n
            sub=[amount(x,depth+1) for x in children.get(r.get("classification_id"),[]) if x.get("data_type_cd")!="T"]
            if sub and all(v is not None for v in sub):return sum(sub,Decimal(0))
            return None
        items=[]
        for row in children.get(root["classification_id"],[]):
            n=amount(row)
            if n is not None and n>0:items.append((clean(row.get("classification_desc")).rstrip(":"),n))
        if not items:raise FedError("No ranked budget categories returned.")
        return d,sorted(items,key=lambda x:x[1],reverse=True)[:5]
    def cash(self,metric,period=None):
        d,rows=self.report("cash",daily(period))
        labels={"cash":"Treasury General Account (TGA) Closing Balance","deposits":"Total TGA Deposits (Table II)","withdrawals":"Total TGA Withdrawals (Table II) (-)"}
        row=exact_row(rows,"account_type",labels[metric])
        # Current DTS places these named closing/flow rows in open_today_bal.
        n=dec(row.get("close_today_bal"))
        if n is None:n=needed(row.get("open_today_bal"),labels[metric])
        return d,n*MILLION
    def limit(self,period=None):
        d,rows=self.report("limit",daily(period))
        def amount(r):return needed(r.get("close_today_bal"),"DTS debt balance")
        statutory=amount(exact_row(rows,"debt_catg","Statutory Debt Limit"))
        explicit=[r for r in rows if r.get("debt_catg")=="Total Debt Subject to Limit"]
        if len(explicit)==1:subject=amount(explicit[0])
        else:
            public=amount(exact_row(rows,"debt_catg","Debt Held by the Public"))
            internal=amount(exact_row(rows,"debt_catg","Intragovernmental Holdings"))
            excluded=[r for r in rows if r.get("debt_catg")=="Debt Not Subject to Limit"]
            other=[r for r in rows if r.get("debt_catg")=="Other Debt Subject to Limit"]
            if not excluded or not other:raise FedError("Debt-limit components missing.")
            subject=public+internal-sum(map(amount,excluded),Decimal(0))+sum(map(amount,other),Decimal(0))
        return d,statutory*MILLION,subject*MILLION,(statutory-subject)*MILLION
    def refunds(self,period=None):
        d,rows=self.report("refunds",daily(period))
        # Each of today's disjoint check/EFT business/individual rows is counted once.
        named=[r for r in rows if r.get("tax_refund_type","").startswith(("Taxes - Business Tax Refunds","Taxes - Individual Tax Refunds"))]
        if not named:
            raise FedError("Refund categories unavailable for the selected date.")
        return d,total(named,"tax_refund_today_amt")*MILLION,total(named,"tax_refund_mtd_amt")*MILLION,total(named,"tax_refund_fytd_amt")*MILLION
    def taxes(self,period=None):
        d,rows=self.report("flow",daily(period))
        named=[r for r in rows if r.get("transaction_type")=="Deposits" and r.get("transaction_catg","").startswith("Taxes - ")]
        return d,total(named,"transaction_today_amt")*MILLION,total(named,"transaction_mtd_amt")*MILLION,total(named,"transaction_fytd_amt")*MILLION
    def rates(self,period=None):
        d,rows=self.report("rates",monthly(period))
        labels=("Treasury Bills","Treasury Notes","Treasury Bonds","Total Marketable")
        return d,[(label,exact_row(rows,"security_desc",label).get("avg_interest_rate_amt")) for label in labels]
    def interest(self,period=None):
        d,rows=self.report("interest",monthly(period))
        # The current detailed table contains disjoint expense line items.
        allowed={"INTEREST EXPENSE ON PUBLIC ISSUES","INTEREST EXPENSE ON GOVT ACCOUNT SERIES"}
        lines=[r for r in rows if r.get("expense_catg_desc") in allowed and not any(str(r.get(k,"")).upper().startswith("TOTAL") for k in ("expense_type_desc","expense_group_desc"))]
        if not lines or len({r.get("src_line_nbr") for r in lines})!=len(lines):raise FedError("Interest line items unavailable or duplicated.")
        return d,total(lines,"month_expense_amt"),total(lines,"fytd_expense_amt")
    def securities(self,period=None):
        d,rows=self.report("securities",monthly(period))
        items=[]
        for name in ("Bills","Notes","Bonds","Treasury Inflation-Protected Securities","Floating Rate Notes"):
            r=exact_row(rows,"security_class_desc",name)
            items.append((name,needed(r.get("total_mil_amt"),name)*MILLION))
        for name in ("Total Marketable","Total Nonmarketable"):
            r=exact_row(rows,"security_type_desc",name)
            items.append((name,needed(r.get("total_mil_amt"),name)*MILLION))
        return d,items
    def auctions(self,upcoming=False):
        today=datetime.now(ZoneInfo("America/New_York")).date().isoformat()
        f="comp_auction_close_date"
        params={"filter":f+(":gte:" if upcoming else ":lte:")+today,"sort":f if upcoming else "-"+f,"page[size]":30}
        rows=self.rows("auctions",params)
        def completed(r):return any(dec(r.get(k)) is not None for k in ("high_yield","high_rate","high_discnt_margin","investment_rate"))
        selected=[r for r in rows if (r.get(f,"")>=today if upcoming else r.get(f,"")<=today) and (not completed(r) if upcoming else completed(r))]
        if not selected:raise FedError("No applicable Treasury auction records returned.")
        return selected[:3]
    def exchange(self,country):
        # Avoid punctuation used in the provider filter DSL, and keep an exact country lookup.
        if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,59}",country):raise FedError("Use a country name, e.g. Canada.")
        aliases={"uk":"United Kingdom","united kingdom":"United Kingdom","canada":"Canada","japan":"Japan","mexico":"Mexico","euro":"Euro Zone"}
        name=aliases.get(country.lower(),country.title())
        rows=self.rows("exchange",{"filter":"country:eq:"+name,"sort":"-record_date,-effective_date","page[size]":20})
        if not rows:raise FedError("No Treasury reporting exchange rate for that country.")
        first=rows[0]
        if dec(first.get("exchange_rate")) is None:raise FedError("Exchange rate not reported.")
        return first
