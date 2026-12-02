"""Read JODI's public annual primary-product CSV files, without an API key."""
import csv
import io
import re
import threading
import time
from datetime import date
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from .client import EIAError, fmt, number

BASE = "https://www.jodidata.org/_resources/files/downloads/oil-data/annual-csv/primary/primaryyear"
COUNTRIES = {
    "canada":"CA","united states":"US","usa":"US","america":"US",
    "united kingdom":"GB","uk":"GB","great britain":"GB",
    "saudi arabia":"SA","china":"CN","india":"IN","japan":"JP",
    "germany":"DE","france":"FR","italy":"IT","spain":"ES",
    "mexico":"MX","brazil":"BR","russia":"RU","norway":"NO",
    "australia":"AU","south korea":"KR","korea":"KR","iraq":"IQ",
    "iran":"IR","kuwait":"KW","uae":"AE","united arab emirates":"AE",
    "venezuela":"VE","nigeria":"NG","argentina":"AR","colombia":"CO",
    "indonesia":"ID","netherlands":"NL","turkey":"TR","algeria":"DZ",
    "egypt":"EG","libya":"LY","qatar":"QA","new zealand":"NZ",
    "south africa":"ZA","kazakhstan":"KZ","angola":"AO","oman":"OM",
}
FIELDS = {
    ("INDPROD","KBD"):("Production","thousand barrels/day"),
    ("TOTIMPSB","KBD"):("Imports","thousand barrels/day"),
    ("TOTEXPSB","KBD"):("Exports","thousand barrels/day"),
    ("REFINOBS","KBD"):("Refinery intake","thousand barrels/day"),
    ("CLOSTLV","KBBL"):("Closing stocks","thousand barrels"),
}
REQUIRED = {"REF_AREA","TIME_PERIOD","ENERGY_PRODUCT","FLOW_BREAKDOWN","UNIT_MEASURE","OBS_VALUE","ASSESSMENT_CODE"}

def country_code(name):
    name=" ".join(name.lower().split())
    code=COUNTRIES.get(name,name.upper())
    if not re.fullmatch("[A-Z]{2}",code):
        raise EIAError("Use a country name such as Canada or a two-letter ISO country code.")
    return code

def parse_csv(raw):
    """Keep only numeric crude-oil observations in the chosen units."""
    try:
        reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        if not REQUIRED.issubset(reader.fieldnames or []):
            raise EIAError("JODI CSV schema changed.")
        records={}
        for row in reader:
            if row.get("ENERGY_PRODUCT")!="CRUDEOIL":
                continue
            key=(row.get("FLOW_BREAKDOWN"),row.get("UNIT_MEASURE"))
            if key not in FIELDS or number(row.get("OBS_VALUE")) is None:
                continue
            area,period=row.get("REF_AREA",""),row.get("TIME_PERIOD","")
            if not re.fullmatch("[A-Z]{2}",area) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",period):
                continue
            records.setdefault(area,{}).setdefault(period,{})[key]=row["OBS_VALUE"]
        return records
    except (UnicodeError,csv.Error):
        raise EIAError("JODI returned an unreadable CSV.") from None

class JodiClient:
    def __init__(self,opener=urlopen,ttl=21600):
        self.opener=opener
        self.ttl=ttl
        self.cache={}
        self.lock=threading.Lock()

    def year(self,year):
        if not 2002<=year<=date.today().year:
            raise EIAError("JODI historical data begins in 2002.")
        with self.lock:
            cached=self.cache.get(year)
            if cached and time.monotonic()-cached[0] < self.ttl:
                return cached[1]
            try:
                req=Request(BASE+str(year)+".csv",headers={"User-Agent":"Limnoria-EIA/1.1.1","Accept":"text/csv,application/octet-stream"})
                with self.opener(req,timeout=20) as r:
                    data=r.read(40_000_001)
                if len(data)>40_000_000:
                    raise EIAError("JODI file too large.")
                result=parse_csv(data)
            except HTTPError as e:
                raise EIAError(f"JODI returned HTTP {e.code}; try again later.",e.code) from None
            except (URLError,OSError):
                raise EIAError("JODI download unavailable; try again later.") from None
            if len(self.cache)>=3:
                self.cache.pop(next(iter(self.cache)))
            self.cache[year]=(time.monotonic(),result)
            return result

    def summary(self,country,period=None):
        code=country_code(country)
        if period and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",period):
            raise EIAError("JODI period must be YYYY-MM.")
        years=[int(period[:4])] if period else [date.today().year,date.today().year-1]
        for year in years:
            try:
                records=self.year(year).get(code,{})
            except EIAError as e:
                if not period and e.status==404 and year==years[0]:
                    continue
                raise
            selected=period or max(records,default=None)
            if selected not in records:
                continue
            values=records[selected]
            items=[f"{label}: {fmt(values[k])} {unit}" if k in values else f"{label}: not reported" for k,(label,unit) in FIELDS.items()]
            return code,selected,items
        raise EIAError("No JODI crude-oil observations returned for that country/period.")
