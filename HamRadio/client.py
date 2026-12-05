"""Keyless amateur-radio data sources and offline calculations."""
import json
import csv
import io
import gzip
import math
import re
import threading
import time
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from collections import OrderedDict

NOAA = "https://services.swpc.noaa.gov/products/"
SOURCES = {
    "flux": ("summary/10cm-flux.json", 900),
    "kp": ("noaa-planetary-k-index.json", 300),
    "speed": ("summary/solar-wind-speed.json", 300),
    "field": ("summary/solar-wind-mag-field.json", 300),
    "scales": ("noaa-scales.json", 300),
}

class HamError(Exception):
    pass

def clean(value, limit=80):
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", "", str(value if value is not None else "")).strip()[:limit]

def numeric(value):
    try:
        n = float(value)
        if not math.isfinite(n):
            raise ValueError
        return n
    except (ValueError, TypeError, OverflowError):
        raise HamError("Observation unavailable")

def number(value):
    return f"{numeric(value):g}"

def stamp(value):
    return clean(value, 30).replace("T", " ").removesuffix("Z") + " UTC" if value else "time unavailable"

def rows(data):
    """Accept current NOAA object rows and legacy header/table rows."""
    if isinstance(data, dict):
        return [data]
    if not isinstance(data, list) or not data:
        raise HamError("No observations returned")
    if isinstance(data[0], list):
        if not all(isinstance(x,str) for x in data[0]):
            raise HamError("Unrecognized data format")
        return [dict(zip(data[0], row)) for row in data[1:] if isinstance(row,list)]
    return [row for row in data if isinstance(row,dict)]

def latest(data, key):
    valid = []
    for row in rows(data):
        try:
            numeric(row.get(key))
            if row.get("time_tag"):
                valid.append(row)
        except HamError:
            pass
    if not valid:
        raise HamError("No valid observations returned")
    return max(valid,key=lambda row:str(row["time_tag"]))

class Client:
    def __init__(self, fetch=None, clock=time.monotonic):
        self.fetch = fetch or self._fetch
        self.clock = clock
        self.cache = OrderedDict()
        self.lock = threading.RLock()
        self.next_request = {}
        self.orbit_blocked = False

    @staticmethod
    def _fetch(url):
        req = urllib.request.Request(url, headers={"User-Agent":"HamRadio-Limnoria/1.1 (amateur radio information plugin)", "Accept":"application/json, application/xml, text/xml, text/csv","Accept-Encoding":"gzip"})
        try:
            class NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self,*args,**kwargs):
                    return None
            opener=urllib.request.build_opener(NoRedirect()) if url.startswith("https://celestrak.org/") else urllib.request.build_opener()
            with opener.open(req, timeout=8) as resp:
                if not resp.geturl().startswith("https://"):
                    raise HamError("Insecure provider redirect")
                if resp.headers.get("Content-Encoding","").lower()=="gzip":
                    with gzip.GzipFile(fileobj=resp) as z:
                        body=z.read(1_000_001)
                else:
                    body = resp.read(1_000_001)
                if len(body)>1_000_000:
                    raise HamError("Provider response too large")
                return body
        except urllib.error.HTTPError as e:
            raise HamError(f"Provider HTTP {e.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise HamError("Provider temporarily unreachable") from None

    def get(self, url, ttl, xml=False, csv_data=False, throttle=None, interval=0, failure_ttl=None):
        with self.lock:
            now=self.clock()
            if url in self.cache:
                expiry, value = self.cache[url]
                if expiry>now:
                    self.cache.move_to_end(url)
                    if isinstance(value,HamError):
                        raise HamError(str(value))
                    return value
            if throttle and now<self.next_request.get(throttle,0):
                raise HamError("Provider cooldown; try again in %d seconds" % math.ceil(self.next_request[throttle]-now))
            if throttle:
                self.next_request[throttle]=now+interval
            try:
                body=self.fetch(url)
                if xml:
                    if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
                        raise HamError("Unexpected XML declaration")
                    value=ET.fromstring(body)
                elif csv_data:
                    value=list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
                else:
                    value=json.loads(body)
                    if url.startswith("https://callook.info/") and isinstance(value,dict):
                        current=value.get("current")
                        other=value.get("otherInfo")
                        value={k:value.get(k) for k in ("status","type")}
                        value["current"]={k:current.get(k) for k in ("callsign","operClass")} if isinstance(current,dict) else {}
                        value["otherInfo"]={"expiryDate":other.get("expiryDate")} if isinstance(other,dict) else {}
            except (HamError, ValueError, ET.ParseError, UnicodeError, csv.Error, OSError, EOFError) as exc:
                value = HamError(str(exc) if isinstance(exc,HamError) else "Provider returned invalid data")
            # Cache failures too, especially HAMQSL's hourly feed.
            self.cache[url]=(self.clock()+(ttl if not isinstance(value,HamError) else failure_ttl if failure_ttl is not None else ttl if xml else min(ttl,60)),value)
            self.cache.move_to_end(url)
            while len(self.cache)>256:
                self.cache.popitem(last=False)
            if isinstance(value,HamError):
                raise HamError(str(value))
            return value

    def noaa(self, source):
        path, ttl = SOURCES[source]
        return self.get(NOAA+path,ttl)

    def solar(self):
        r=latest(self.noaa("flux"),"flux")
        return f"SFI: {number(r['flux'])} sfu | {stamp(r['time_tag'])} | NOAA SWPC"

    def kp(self):
        r=latest(self.noaa("kp"),"Kp")
        return f"Kp: {number(r['Kp'])} | {stamp(r['time_tag'])} | NOAA SWPC"

    def wind(self):
        a=latest(self.noaa("speed"),"proton_speed")
        b=latest(self.noaa("field"),"bz_gsm")
        return [f"Speed: {number(a['proton_speed'])} km/s | {stamp(a['time_tag'])} | NOAA SWPC",
                f"Bz: {number(b['bz_gsm'])} nT | Bt: {number(b.get('bt'))} nT | {stamp(b['time_tag'])} | NOAA SWPC"]

    def scales(self, forecast=False):
        d=self.noaa("scales")
        if not isinstance(d,dict):
            raise HamError("Unexpected NOAA scales response")
        result=[]
        for key in ("1","2","3") if forecast else ("0",):
            r=d.get(key)
            if not isinstance(r,dict):
                continue
            def scale(k):
                v=r.get(k)
                return clean(v.get("Scale")) or "?" if isinstance(v,dict) else "?"
            def probability(k,p):
                v=r.get(k)
                return clean(v.get(p)) or "?" if isinstance(v,dict) else "?"
            date=clean(r.get("DateStamp"))
            if forecast:
                result.append(f"{date} UTC | G{scale('G')} | R1-R2 risk: {probability('R','MinorProb')}% | R3+ risk: {probability('R','MajorProb')}% | S1+ risk: {probability('S','Prob')}% | NOAA SWPC")
            else:
                result.append(f"G{scale('G')} geomagnetic | R{scale('R')} radio blackout | S{scale('S')} radiation | {stamp(date+' '+clean(r.get('TimeStamp')))} | NOAA SWPC")
        if not result:
            raise HamError("NOAA scales unavailable")
        return result

    def bands(self):
        root=self.get("https://www.hamqsl.com/solarxml.php",3600,xml=True)
        updated=clean(root.findtext(".//updated")) or "time unavailable"
        found={}
        for band in root.findall(".//calculatedconditions/band"):
            name=clean(band.get("name"),16)
            period=clean(band.get("time"),10).lower()
            value=clean(band.text,20)
            if name and period in ("day","night") and value:
                found.setdefault(name,{})[period]=value
        if not found:
            raise HamError("HAMQSL band estimates unavailable")
        return [f"{name} | Day: {v.get('day','?')} | Night: {v.get('night','?')}" for name,v in list(found.items())[:8]], updated

    def callsign(self, call):
        call=call.upper()
        if not re.fullmatch(r"[A-Z0-9]{3,8}",call) or not any(c.isdigit() for c in call) or not any(c.isalpha() for c in call):
            raise HamError("Enter a base U.S. amateur callsign (e.g. W1AW)")
        d=self.get("https://callook.info/"+call+"/json",3600)
        if not isinstance(d,dict):
            raise HamError("Unexpected callsign response")
        status=d.get("status")
        if status=="INVALID":
            return f"{call} | Not found in U.S. callbook | Callook"
        if status!="VALID":
            raise HamError("Callbook lookup unavailable")
        c=d.get("current") or {}
        if not isinstance(c,dict) or clean(c.get("callsign")).upper()!=call:
            raise HamError("Unexpected callsign response")
        # Do not display personal names, addresses, FRNs or precise location.
        extra=d.get("otherInfo") or {}
        expires=clean(extra.get("expiryDate")) if isinstance(extra,dict) else ""
        return f"{call} | Record found | Type: {clean(d.get('type')) or 'unknown'} | Class: {clean(c.get('operClass')) or 'N/A'}"+(f" | Expires: {expires}" if expires else "")+" | Callook (US)"

def grid(locator):
    s=locator.upper()
    if not re.fullmatch(r"[A-R]{2}(?:[0-9]{2}(?:[A-X]{2}(?:[0-9]{2})?)?)?",s):
        raise HamError("Use a 2, 4, 6 or 8 character Maidenhead grid")
    lon=(ord(s[0])-65)*20-180
    lat=(ord(s[1])-65)*10-90
    dx,dy=20,10
    if len(s)>=4:
        dx,dy=2,1
        lon+=int(s[2])*dx;lat+=int(s[3])*dy
    if len(s)>=6:
        dx/=24;dy/=24
        lon+=(ord(s[4])-65)*dx;lat+=(ord(s[5])-65)*dy
    if len(s)==8:
        dx/=10;dy/=10
        lon+=int(s[6])*dx;lat+=int(s[7])*dy
    return lat+dy/2,lon+dx/2

def distance(a,b):
    lat1,lon1=map(math.radians,grid(a));lat2,lon2=map(math.radians,grid(b))
    dlon=lon2-lon1
    h=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    angle=2*math.asin(math.sqrt(min(1,max(0,h))))
    y=math.sin(dlon)*math.cos(lat2)
    x=math.cos(lat1)*math.sin(lat2)-math.sin(lat1)*math.cos(lat2)*math.cos(dlon)
    bearing=None if angle<1e-12 or abs(angle-math.pi)<1e-8 else math.degrees(math.atan2(y,x))%360
    return 6371.0088*angle,bearing

def antenna(mhz):
    f=numeric(mhz)
    if not 0.01<=f<=300000:
        raise HamError("Frequency must be 0.01–300000 MHz")
    return 299.792458/f,468/f,234/f

PHONETIC="Alfa Bravo Charlie Delta Echo Foxtrot Golf Hotel India Juliett Kilo Lima Mike November Oscar Papa Quebec Romeo Sierra Tango Uniform Victor Whiskey X-ray Yankee Zulu".split()
def phonetic(value):
    s=value.upper()
    if not re.fullmatch(r"[A-Z0-9/ -]{1,20}",s):
        raise HamError("Use up to 20 letters, digits, spaces, slash or hyphen")
    return " ".join(PHONETIC[ord(c)-65] if "A"<=c<="Z" else "Slash" if c=="/" else "Dash" if c=="-" else c for c in s if c!=" ")

Q_CODES={"QRL":"Are you busy? / I am busy", "QRM":"Interference from other stations", "QRN":"Atmospheric noise/static", "QRP":"Reduce power / low-power operation", "QRS":"Send more slowly", "QRT":"Stop transmitting", "QRV":"Ready", "QRZ":"Who is calling me?", "QSB":"Signal fading", "QSL":"Acknowledgment / confirm receipt", "QSO":"Radio contact", "QSY":"Change frequency", "QTH":"Location"}
