"""Fixed public vulnerability providers, bounded HTTPS reads and cached lookups."""
import datetime as dt
import gzip
import json
import math
import re
import threading
import time
from collections import OrderedDict
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

NVD="https://services.nvd.nist.gov/rest/json/cves/2.0"
CVE="https://cveawg.mitre.org/api/cve/"
KEV="https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
EPSS="https://api.first.org/data/v1/epss"
DSA="https://salsa.debian.org/security-tracker-team/security-tracker/-/raw/master/data/DSA/list"
DEBIAN="https://security-tracker.debian.org/tracker/data/json"
CVE_RE=re.compile(r"CVE-[0-9]{4}-[0-9]{4,19}",re.I)
RELEASES=("trixie","bookworm","bullseye","forky","sid")
SOURCE_NAMES=("NVD","CVE Program","CISA KEV","FIRST EPSS","Debian advisories","Debian tracker")

class CyberError(Exception):
    pass

def clean(v,limit=180):
    if v is None:return ""
    return re.sub(r"\s+"," ",re.sub(r"[\x00-\x1f\x7f-\x9f]"," ",str(v))).strip()[:limit]

def cve_id(value):
    v=value.upper()
    if not CVE_RE.fullmatch(v):raise CyberError("Use a valid CVE ID (e.g. CVE-2021-44228)")
    return v

def number(v):
    try:
        n=float(v)
        if not math.isfinite(n):return None
        return n
    except (ValueError,TypeError,OverflowError):return None

def date(v):
    try:
        d=dt.datetime.fromisoformat(str(v).replace("Z","+00:00"))
        return d.replace(tzinfo=dt.timezone.utc) if d.tzinfo is None else d.astimezone(dt.timezone.utc)
    except (ValueError,TypeError):return None

def english(values,key="value"):
    if not isinstance(values,list):return ""
    return next((clean(v.get(key),600) for v in values if isinstance(v,dict) and str(v.get("lang","")).lower().startswith("en") and v.get(key)),"")

def links(items):
    out=[]
    for v in items if isinstance(items,list) else []:
        if not isinstance(v,dict):continue
        u=v.get("url")
        if not isinstance(u,str) or len(u)>190 or not re.fullmatch(r"https://[^\s\x00-\x1f\x7f]+",u):continue
        try:
            p=urlsplit(u)
            if not p.hostname or p.username or p.password:continue
        except ValueError:continue
        # Return official/advisory references, not exploit repositories or arbitrary payload URLs.
        tags=v.get("tags") or []
        if not any(t in tags for t in ("Vendor Advisory","Patch","Mitigation","Third Party Advisory","vendor-advisory","patch")):continue
        if u not in out:out.append(u)
    return out[:8]

def score(v):
    for key,version in (("cvssMetricV40","4.0"),("cvssMetricV31","3.1"),("cvssMetricV30","3.0"),("cvssMetricV2","2.0")):
        group=v.get("metrics",{}).get(key,[])
        if not isinstance(group,list):continue
        for row in sorted((x for x in group if isinstance(x,dict)),key=lambda x:x.get("type")!="Primary"):
            data=row.get("cvssData") or {}
            n=number(data.get("baseScore"))
            if n is None or not 0<=n<=10:continue
            severity=clean(data.get("baseSeverity") or row.get("baseSeverity"),15).upper()
            if not severity:severity="CRITICAL" if n>=9 and version!="2.0" else "HIGH" if n>=7 else "MEDIUM" if n>=4 else "LOW" if n>0 else "NONE"
            return n,severity,version,clean(row.get("source"),60)
    return None,"UNSCORED","",""

def nvd_record(row):
    c=row.get("cve",{}) if isinstance(row,dict) else {}
    ident=cve_id(str(c.get("id","")))
    n,sev,version,authority=score(c)
    return dict(id=ident,description=english(c.get("descriptions")),published=clean(c.get("published"),25),modified=clean(c.get("lastModified"),25),status=clean(c.get("vulnStatus"),32),score=n,severity=sev,version=version,authority=authority,refs=links(c.get("references")),source="NVD",record_title="")

def cve_record(data):
    meta=data.get("cveMetadata") or {}
    cna=(data.get("containers") or {}).get("cna") or {}
    ident=cve_id(str(meta.get("cveId","")))
    metrics={}
    for m in cna.get("metrics",[]):
        if not isinstance(m,dict):continue
        for cv,key in (("cvssV4_0","cvssMetricV40"),("cvssV3_1","cvssMetricV31"),("cvssV3_0","cvssMetricV30"),("cvssV2_0","cvssMetricV2")):
            if isinstance(m.get(cv),dict):metrics.setdefault(key,[]).append({"cvssData":m[cv],"source":meta.get("assignerShortName"),"type":"Primary"})
    n,sev,version,authority=score({"metrics":metrics})
    return dict(id=ident,description=english(cna.get("descriptions")),published=clean(meta.get("datePublished"),25),modified=clean(meta.get("dateUpdated"),25),status=clean(meta.get("state"),32),score=n,severity=sev,version=version,authority=authority,refs=links(cna.get("references")),source="CVE Program",record_title=clean(cna.get("title"),100))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class Client:
    def __init__(self,keyfile=None,fetch=None,clock=time.monotonic,sleep=time.sleep):
        self.keyfile=keyfile
        self.fetch=fetch or self._fetch
        self.clock=clock
        self.sleep=sleep
        self.lock=threading.RLock()
        self.cache=OrderedDict()
        self.nvd_cache=OrderedDict()
        self.health={}
        self.next_nvd=0
        self.pause={}
        self.tracker_cache=None

    def _fetch(self,url,source,limit):
        headers={"User-Agent":"CyberWatch-Limnoria/1.0.1 (defensive security advisory lookup)","Accept":"application/json, text/plain","Accept-Encoding":"gzip"}
        if source=="NVD" and self.keyfile:
            try:
                with open(self.keyfile,"r",encoding="utf-8") as f:key=f.read(512).strip()
                if not re.fullmatch(r"[A-Za-z0-9_-]{8,128}",key):raise ValueError
                headers["apiKey"]=key
            except (OSError,ValueError):raise CyberError("NVD key file unavailable or invalid")
        try:
            # No redirects for credential-bearing requests; fixed source URLs only.
            opener=build_opener(NoRedirect()) if source=="NVD" else build_opener()
            with opener.open(Request(url,headers=headers),timeout=18) as response:
                if not response.geturl().startswith("https://"):raise CyberError("Insecure provider redirect")
                if response.headers.get("Content-Encoding","").lower()=="gzip":
                    with gzip.GzipFile(fileobj=response) as f:body=f.read(limit+1)
                else:body=response.read(limit+1)
                if len(body)>limit:raise CyberError("Provider response exceeds size limit")
                return body
        except HTTPError as e:
            if e.code==429:
                try:seconds=max(60,min(3600,int(e.headers.get("Retry-After","60"))))
                except (ValueError,TypeError):seconds=60
                self.pause[source]=self.clock()+seconds
            raise CyberError(f"{source} HTTP {e.code}") from None
        except (URLError,TimeoutError,OSError,EOFError):raise CyberError(f"{source} temporarily unavailable") from None

    def get(self,url,source,ttl=600,limit=8*1024*1024,text=False,cache=True):
        with self.lock:
            now=self.clock()
            if cache and url in self.cache:
                expiry,val=self.cache[url]
                if expiry>now:
                    self.cache.move_to_end(url)
                    if isinstance(val,CyberError):raise CyberError(str(val))
                    return val
            if now<self.pause.get(source,0):raise CyberError(f"{source} cooling down; try again later")
            if source=="NVD":
                # At most one fresh request per six seconds across all callers.
                delay=self.next_nvd-now
                if delay>0:self.sleep(delay)
                self.next_nvd=self.clock()+6.1
            try:
                body=self.fetch(url,source,limit)
                val=body.decode("utf-8") if text else json.loads(body)
                self.health[source]="OK"
            except (CyberError,ValueError,UnicodeError) as exc:
                val=CyberError(str(exc) if isinstance(exc,CyberError) else f"{source} returned invalid data")
                self.health[source]=clean(str(val),110)
            if cache:
                self.cache[url]=(self.clock()+(min(ttl,60) if isinstance(val,CyberError) else ttl),val)
                self.cache.move_to_end(url)
                while len(self.cache)>16:self.cache.popitem(last=False)
            if isinstance(val,CyberError):raise val
            return val

    def nvd(self,params):
        # Cache only compact parsed CVE records, never the large raw NVD pages.
        url=NVD+"?"+urlencode(params)
        with self.lock:
            now=self.clock()
            cached=self.nvd_cache.get(url)
            if cached and cached[0]>now:
                self.nvd_cache.move_to_end(url)
                if isinstance(cached[1],CyberError):raise CyberError(str(cached[1]))
                return cached[1]
            try:
                data=self.get(url,"NVD",600,16*1024*1024,cache=False)
                if not isinstance(data,dict) or not isinstance(data.get("vulnerabilities"),list) or type(data.get("totalResults")) is not int:
                    raise CyberError("NVD returned unexpected data")
                try:result=[nvd_record(v) for v in data["vulnerabilities"]]
                except (CyberError,AttributeError,TypeError,ValueError):raise CyberError("NVD returned invalid CVE record") from None
                value=(result,data["totalResults"])
            except CyberError as exc:
                value=CyberError(str(exc))
                self.health["NVD"]=clean(str(exc),110)
            self.nvd_cache[url]=(self.clock()+(60 if isinstance(value,CyberError) else 600),value)
            self.nvd_cache.move_to_end(url)
            while len(self.nvd_cache)>32:self.nvd_cache.popitem(last=False)
            if isinstance(value,CyberError):raise value
            return value

    def lookup(self,ident):
        ident=cve_id(ident)
        try:
            rows,_=self.nvd({"cveId":ident})
            if rows and rows[0]["id"]==ident:return rows[0]
        except CyberError:pass
        data=self.get(CVE+ident,"CVE Program",3600)
        if not isinstance(data,dict) or "cveMetadata" not in data:raise CyberError("CVE record not available")
        try:r=cve_record(data)
        except (AttributeError,TypeError,ValueError):raise CyberError("Unexpected CVE record format") from None
        if r["id"]!=ident:raise CyberError("Unexpected CVE record ID")
        return r

    @staticmethod
    def window(days=7,modified=False,now=None):
        now=now or dt.datetime.now(dt.timezone.utc)
        now=now.replace(minute=(now.minute//15)*15,second=0,microsecond=0)
        prefix="lastMod" if modified else "pub"
        return {prefix+"StartDate":(now-dt.timedelta(days=days)).isoformat(timespec="milliseconds"),prefix+"EndDate":now.isoformat(timespec="milliseconds")}

    def recent(self,query=None,critical=False,days=7,modified=False,now=None):
        # Fetch bounded sets, sort locally by publication/modification date.
        params=self.window(days,modified,now)
        if query:params["keywordSearch"]=query
        rows={}
        for severity in ("cvssV3Severity","cvssV4Severity") if critical else (None,):
            p=dict(params)
            if severity:p[severity]="CRITICAL"
            start=0
            while True:
                r,total=self.nvd(dict(p,resultsPerPage=200,startIndex=start))
                if total>2000:
                    raise CyberError("Too many NVD matches in the selected window; narrow the query or try again later")
                for item in r:
                    if item["status"].casefold()=="rejected":continue
                    if critical and item["severity"]!="CRITICAL":continue
                    rows[item["id"]]=item
                start+=200
                if start>=total:break
        return sorted(rows.values(),key=lambda x:(x["modified" if modified else "published"],x["id"]),reverse=True)

    def kev(self):
        d=self.get(KEV,"CISA KEV",900)
        if not isinstance(d,dict) or not isinstance(d.get("vulnerabilities"),list) or not d["vulnerabilities"]:
            raise CyberError("Invalid or empty CISA KEV catalog")
        rows=[]
        for v in d["vulnerabilities"]:
            if not isinstance(v,dict):continue
            try:ident=cve_id(str(v.get("cveID","")))
            except CyberError:continue
            rows.append(dict(id=ident,vendor=clean(v.get("vendorProject"),90),product=clean(v.get("product"),100),title=clean(v.get("vulnerabilityName"),130),added=clean(v.get("dateAdded"),10),due=clean(v.get("dueDate"),10),ransomware=clean(v.get("knownRansomwareCampaignUse"),30) or "Unknown",action=clean(v.get("requiredAction"),220),description=clean(v.get("shortDescription"),240)))
        if not rows:raise CyberError("CISA KEV catalog has no valid entries")
        return sorted(rows,key=lambda x:(x["added"],x["id"]),reverse=True)

    def epss(self,ident,history=False):
        ident=cve_id(ident)
        params={"cve":ident}
        if history:params["scope"]="time-series"
        d=self.get(EPSS+"?"+urlencode(params),"FIRST EPSS",3600)
        if not isinstance(d,dict) or d.get("status")!="OK" or not isinstance(d.get("data"),list):
            raise CyberError("Unexpected FIRST EPSS response")
        if not d["data"]:return []
        row=d["data"][0]
        if not isinstance(row,dict) or row.get("cve")!=ident:raise CyberError("Unexpected EPSS CVE")
        values=row.get("time-series",row.get("time_series",[])) if history else [row]
        if history and not isinstance(values,list):raise CyberError("Unexpected FIRST EPSS history")
        if history:values=[row]+values
        out=[]
        for item in values:
            if not isinstance(item,dict):continue
            v=number(item.get("epss"));p=number(item.get("percentile"))
            if v is not None and p is not None and 0<=v<=1 and 0<=p<=1:out.append((clean(item.get("date"),10),v,p))
        return sorted(set(out),reverse=True)

    def dsa(self):
        body=self.get(DSA,"Debian advisories",900,8*1024*1024,text=True)
        return parse_dsa(body)

    def tracker(self):
        # Only fetch on demand. Large dataset isolated from the normal cache.
        with self.lock:
            if self.tracker_cache and self.clock()-self.tracker_cache[0]<3600:return self.tracker_cache[1]
            self.tracker_cache=None
            d=self.get(DEBIAN,"Debian tracker",3600,128*1024*1024,cache=False)
            if not isinstance(d,dict) or not d:raise CyberError("Unexpected Debian tracker response")
            # Keep only compact release status data; discard verbose descriptions/repository metadata.
            result={}
            for package,records in d.items():
                if not isinstance(records,dict):continue
                items={}
                for ident,r in records.items():
                    if not CVE_RE.fullmatch(ident) or not isinstance(r,dict):continue
                    releases=r.get("releases")
                    if not isinstance(releases,dict):continue
                    info={}
                    for rel,v in releases.items():
                        if rel not in RELEASES or not isinstance(v,dict):continue
                        info[rel]=(clean(v.get("status"),24),clean(v.get("fixed_version"),80),clean(v.get("urgency"),35))
                    if info:items[ident]=info
                if items:result[package]=items
            del d
            if not result:raise CyberError("Debian tracker has no supported records")
            self.tracker_cache=(self.clock(),result)
            return result

def parse_dsa(body):
    out=[];current=None
    for line in body.splitlines():
        m=re.match(r"^\[(\d{2} [A-Za-z]{3} \d{4})\]\s+(DSA-\d+-\d+)\s+(\S+)\s*-\s*(.*)$",line)
        if m:
            try:d=dt.datetime.strptime(m[1],"%d %b %Y").date().isoformat()
            except ValueError:continue
            current={"id":m[2],"date":d,"package":clean(m[3],80),"title":clean(m[4],100),"cves":[],"releases":{}}
            out.append(current);continue
        if current is None:continue
        if line.lstrip().startswith("{"):
            current["cves"].extend(x.upper() for x in CVE_RE.findall(line))
        m=re.match(r"^\s+\[([a-z0-9-]+)\]\s+-\s+(\S+)\s+(.+)$",line)
        if m:current["releases"][m[1]]=clean(m[3],80)
    if not out:raise CyberError("Invalid or empty Debian advisory list")
    return out
