"""Bounded, read-only EIA API v2 client (standard library only)."""
import json
import math
import re
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

BASE = "https://api.eia.gov/v2/"
RETAIL = "electricity/retail-sales"
PROFILE = "electricity/state-electricity-profiles/summary"
CAPABILITY = "electricity/state-electricity-profiles/capability"
OPERATIONS = "electricity/electric-power-operational-data"
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY US".split())
SECTORS = {"all":"ALL", "residential":"RES", "commercial":"COM", "industrial":"IND", "transportation":"TRA", "res":"RES", "com":"COM", "ind":"IND", "tra":"TRA"}

# Verified against EIA's public petroleum history tables.
PETROLEUM = {
    "production": ("MCRFPUS1.M", "Crude production", ""),
    "rate": ("MCRFPUS2.M", "Crude production rate", ""),
    "imports": ("MCRIMUS1.M", "Crude imports", ""),
    "exports": ("MCREXUS1.M", "Crude exports", ""),
    "consumption": ("MTTUPUS1.M", "Petroleum product supplied (consumption proxy)", ""),
    "refinery": ("MCRRIUS1.M", "Crude refinery net inputs", ""),
    "stocks": ("MCESTUS1.M", "Commercial crude stocks (excluding SPR)", ""),
    "spr": ("MCSSTUS1.M", "Strategic Petroleum Reserve stocks", ""),
    "gasoline": ("MGFUPUS1.M", "Finished gasoline product supplied", ""),
    "reserves": ("RES_EPCCOND_R01_NUS_MMBBL.A", "Crude + lease condensate proved reserves", "Historical API series (through 2021); newer report: https://www.eia.gov/naturalgas/crudeoilreserves/"),
    "sales": ("C100000001.M", "Prime supplier gasoline sales", "Historical series (survey ended in 2022)"),
}
WEEKLY = {
    "production": ("WCRFPUS2.W", "Crude production rate", "thousand barrels/day"),
    "imports": ("WCRIMUS2.W", "Crude import rate", "thousand barrels/day"),
    "exports": ("WCREXUS2.W", "Crude export rate", "thousand barrels/day"),
    "stocks": ("WCESTUS1.W", "Commercial crude stocks (excludes SPR)", "thousand barrels"),
    "spr": ("WCSSTUS1.W", "Strategic Petroleum Reserve stocks", "thousand barrels"),
}
ALIASES = {"reserve":"reserves", "prod":"production", "import":"imports", "export":"exports", "use":"consumption", "inventory":"stocks", "stock":"stocks", "supply":"consumption"}

class EIAError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status

    @property
    def temporary(self):
        return self.status in (502, 503, 504)

def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None

def fmt(value):
    n = number(value)
    if n is None:
        return "not reported"
    if n.is_integer():
        return f"{n:,.0f}"
    return f"{n:,.3f}".rstrip("0").rstrip(".")

def clean(value):
    return " ".join(str(value or "").split())

def latest(rows, field):
    return next((r for r in rows if number(r.get(field)) is not None), None)

def state_code(value):
    code = value.upper()
    if code not in STATES:
        raise EIAError("Use a two-letter US state code (TX, CA, NY, etc.) or US.")
    return code

def period_params(period, annual=False):
    if not period:
        return {}
    if not re.fullmatch(r"[0-9]{4}" if annual else r"[0-9]{4}-(0[1-9]|1[0-2])", period):
        raise EIAError("Use YYYY for annual data or YYYY-MM for monthly data.")
    return {"start":period, "end":period}

def data_params(fields, facets, frequency, period=None, length=12):
    p = {"frequency":frequency, "data[]":fields, "sort[0][column]":"period", "sort[0][direction]":"desc", "length":length}
    p.update({f"facets[{k}][]": v for k,v in facets.items()})
    p.update(period_params(period, frequency in ("annual","yearly")))
    return p

def observation(row, field, units=""):
    if row is None:
        return "not reported"
    unit = clean(row.get(field+"-units") or row.get("units") or units)
    unit = {"MBBL":"thousand barrels", "MMBBL":"million barrels", "MBBL/D":"thousand barrels/day", "MBBLPD":"thousand barrels/day", "MGAL/D":"thousand gallons/day", "MGALPD":"thousand gallons/day"}.get(unit.upper(),unit)
    return f"{fmt(row.get(field))} {unit} ({clean(row.get('period'))})".replace("  ("," (")

class Client:
    def __init__(self, key, ttl=900, opener=urlopen):
        self.key = key
        self.ttl = ttl
        self.opener = opener
        self.cache = {}
        self.lock = threading.RLock()

    def get(self, route, params=None):
        params = dict(params or {})
        query = urlencode(params, doseq=True)
        ck = (route, query)
        with self.lock:
            cached = self.cache.get(ck)
            if cached and time.monotonic()-cached[0] < self.ttl:
                return cached[1]
        if not self.key:
            raise EIAError("API key not configured. Ask the bot administrator.")
        req = Request(BASE + route + "?" + urlencode({"api_key":self.key}) + ("&"+query if query else ""), headers={"User-Agent":"Limnoria-EIA/1.1.1", "Accept":"application/json"})
        try:
            with self.opener(req, timeout=12) as res:
                raw = res.read(8_000_001)
            if len(raw)>8_000_000:
                raise EIAError("EIA response too large.")
            payload = json.loads(raw)
        except HTTPError as exc:
            if exc.code in (401,403):
                raise EIAError("EIA rejected the API key or access.") from None
            if exc.code == 429:
                raise EIAError("EIA rate limit reached; try again later.") from None
            raise EIAError(f"EIA returned HTTP {exc.code}; try again later.", exc.code) from None
        except (URLError, OSError, ValueError):
            raise EIAError("EIA is temporarily unavailable or returned invalid data.") from None
        # Do not expose API echo fields or raw error strings (may include key).
        response = payload.get("response") if isinstance(payload,dict) else None
        if not isinstance(response,dict):
            raise EIAError("EIA rejected the data request.")
        with self.lock:
            if len(self.cache)>=256:
                self.cache.pop(next(iter(self.cache)))
            self.cache[ck] = (time.monotonic(), response)
        return response

    def rows(self, route, params):
        data = self.get(route, params).get("data")
        if not isinstance(data,list):
            raise EIAError("EIA returned no data table.")
        return [r for r in data if isinstance(r,dict)]

    def series(self, code, period=None, annual=False, count=1, preference="plain"):
        """Use API v2 compatibility route with minimal optional query parameters.
        Retry alternate parameter shapes only for temporary gateway failures.
        Always select and filter returned observations locally.
        """
        dates = period_params(period, annual)
        sorted_params = {"sort[0][column]":"period", "sort[0][direction]":"desc", "length":12}
        minimal = {"length":1 if count==1 else 12}
        variants = [sorted_params, minimal, {}] if preference=="sorted" else [minimal, {}, sorted_params] if preference=="length" else [{}, minimal, sorted_params]
        if period:
            # EIA's dated requests sometimes return 503 even when the same
            # series is available. Select the exact period from a bounded
            # unfiltered response first; request a date filter only if needed.
            unfiltered = [sorted_params, {}] if preference=="sorted" else [{}, sorted_params]
            filtered = [dates, {**sorted_params, **dates}]
            last_error = None
            filtered_success = False
            for params in unfiltered + filtered:
                try:
                    rows = self.rows("seriesid/"+code, params)
                    matches = [r for r in rows if str(r.get("period"))==period]
                    if matches:
                        return matches
                    if "start" in params:
                        filtered_success = True
                except EIAError as e:
                    if not e.temporary:
                        raise
                    last_error = e
            if filtered_success:
                return []
            if last_error:
                raise last_error
            return []
        for i, params in enumerate(variants):
            try:
                rows = self.rows("seriesid/"+code, params)
                return sorted(rows, key=lambda r:str(r.get("period","")), reverse=True)
            except EIAError as e:
                if not e.temporary or i==len(variants)-1:
                    raise

    def weekly(self,metric):
        code,label,units=WEEKLY[metric]
        row=latest(self.series("PET."+code),"value")
        return label+": "+observation(row,"value",units)

    def petroleum(self, metric, period=None, count=1):
        code,label,note = PETROLEUM[metric]
        pref = "sorted" if metric=="production" else "length" if metric in ("imports","exports","consumption","spr") else "plain"
        try:
            rows = self.series("PET."+code,period,code.endswith(".A"),count,pref)
        except EIAError as exc:
            if metric!="reserves" or not exc.temporary:
                raise
            # Combined reserves route is failing; report the distinct black-oil
            # series explicitly, never relabel it as including condensate.
            rows = self.series("PET.RCRR01NUS_1.A",period,True,count)
            label = "Crude-only proved reserves (excludes lease condensate)"
            note = "Historical API series (through 2021); combined series unavailable"
        valid = [r for r in rows if number(r.get("value")) is not None][:count]
        default = "million barrels" if metric=="reserves" else "thousand gallons/day" if metric=="sales" else "thousand barrels/day" if metric=="rate" else "thousand barrels"
        if not valid:
            return f"{label}: not reported" + (f" | {note}" if note else "")
        return f"{label}: " + " | ".join(observation(row,"value",default) for row in valid) + (f" | {note}" if note else "")

    def retail(self,state,sector,period=None,fields=None):
        fields = fields or ["sales","price","revenue","customers"]
        ids = {"sales":"SALES","price":"PRICE","revenue":"REV","customers":"CUSTOMERS"}
        # Query the exact series required, not every data column. Same-period
        # summaries keep observations aligned even if a series is delayed.
        by_field = {}
        failures = {}
        for field in fields:
            try:
                rows=self.series(f"ELEC.{ids[field]}.{state}-{sector}.M",period)
                by_field[field]={str(r["period"]):r for r in rows if "period" in r and number(r.get(field)) is not None}
            except EIAError as e:
                if not e.temporary:
                    raise
                failures[field]=e
        if not any(by_field.values()):
            if failures:
                raise next(iter(failures.values()))
            raise EIAError("No retail data for that state, sector and period.")
        available=[set(rows) for rows in by_field.values() if rows]
        common=set.intersection(*available)
        selected=period or max(common or set.union(*available))
        row={"period":selected,"_unavailable":list(failures)}
        for field, rows in by_field.items():
            obs=rows.get(selected,{})
            if field in obs:
                row[field]=obs[field]
                if field+"-units" in obs:
                    row[field+"-units"]=obs[field+"-units"]
        return row

    def generation(self,state,period=None):
        return latest(self.series(f"ELEC.GEN.ALL-{state}-99.M",period),"generation")

    def capacity(self,state,period=None):
        # Dedicated capability route: its catalog confirms TOT = all sectors,
        # ALL = all energy sources, and capability is net summer MW.
        p=data_params(["capability"],{"stateId":[state],"producertypeid":["TOT"],"energysourceid":["ALL"]},"annual",period,length=1)
        try:
            rows=self.rows(CAPABILITY+"/data",p)
            rows=sorted(rows,key=lambda r:str(r.get("period","")),reverse=True)
            if period:
                rows=[r for r in rows if str(r.get("period"))==period]
            return latest(rows,"capability"),"capability"
        except EIAError as e:
            if not e.temporary:
                raise
            return self.state_profile(state,period,capacity_only=True)["capacity"]

    def state_profile(self,state,period=None,capacity_only=False):
        # Resolve field and facet names from published route metadata rather than guessing IDs.
        meta=self.get(PROFILE)
        fields={}
        labels={"capacity":"net summer capacity all sectors", "price":"average retail price of electricity", "generation":"net generation all sectors", "sales":"retail sales of electricity total electric industry", "source":"prime source"}
        def normalize(s):
            return " ".join(re.findall(r"[a-z0-9]+",str(s).lower()))
        for field,desc in meta.get("data",{}).items():
            name=normalize(desc.get("alias") or desc.get("name") or desc.get("description") or field) if isinstance(desc,dict) else normalize(desc)
            for role,target in labels.items():
                if "rank" not in name and (name==target or name.startswith(target+" ") or (role=="generation" and name=="net generation")):
                    fields[role]=field
        if "capacity" not in fields:
            raise EIAError("EIA state-capacity field was not found in the catalog.")
        facets=meta.get("facets",[])
        location=next((f["id"] for f in facets if isinstance(f,dict) and f.get("id") in ("stateid","state","location")),None)
        if location is None:
            location=next((f["id"] for f in facets if isinstance(f,dict) and "state" in str(f.get("description","")).lower()),None)
        if not location:
            raise EIAError("EIA state facet was not found in the catalog.")
        freq=next((f["id"] for f in meta.get("frequency",[]) if isinstance(f,dict) and f.get("id") in ("annual","yearly")),"annual")
        if capacity_only:
            fields={"capacity":fields["capacity"]}
        p=data_params(list(fields.values()),{location:[state]},freq,period)
        try:
            rows=self.rows(PROFILE+"/data",p)
        except EIAError as e:
            if not e.temporary:
                raise
            # Do not silently substitute an unrelated measure for capacity.
            # Retrieve the bounded state/year table then select latest locally.
            p.pop("sort[0][column]",None)
            p.pop("sort[0][direction]",None)
            p["length"]=100
            rows=self.rows(PROFILE+"/data",p)
        rows=sorted(rows,key=lambda r:str(r.get("period","")),reverse=True)
        if period:
            rows=[r for r in rows if str(r.get("period"))==period]
        if not rows:
            raise EIAError("No annual profile for that state/year; try a state code.")
        row=dict(rows[0])
        for field in fields.values():
            desc=meta["data"].get(field,{})
            if isinstance(desc,dict) and desc.get("units"):
                row.setdefault(field+"-units",desc["units"])
        return {role:(row,field) for role,field in fields.items()}
