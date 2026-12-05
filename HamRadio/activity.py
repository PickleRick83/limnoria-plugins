"""Read-only amateur radio spot feeds and space weather notices."""
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode, quote
import math
import re
from .client import HamError, clean, numeric, NOAA, stamp

POTA="https://api.pota.app/spot/activator"
SPOTS="https://www.spottedham.com/api/v1/spots"
PSK="https://retrieve.pskreporter.info/query"
BANDS={"160m":(1.8,2),"80m":(3.5,4),"60m":(5.25,5.45),"40m":(7,7.3),"30m":(10.1,10.15),"20m":(14,14.35),"17m":(18.068,18.168),"15m":(21,21.45),"12m":(24.89,24.99),"10m":(28,29.7),"6m":(50,54),"4m":(70,71),"2m":(144,148),"1.25m":(222,225),"70cm":(420,450),"33cm":(902,928),"23cm":(1240,1300)}
MODES={"CW","SSB","USB","LSB","FM","AM","FT8","FT4","RTTY","JS8","PSK31","DATA","DIGITAL"}

def utc(value):
    try:
        d=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    except (ValueError,TypeError,OverflowError):
        return None

def recent(d,now,hours):
    return d is not None and now-timedelta(hours=hours)<=d<=now+timedelta(minutes=5)

def parse_filters(words, mode=None):
    band=None; page=1; chosen=mode; page_seen=False
    for raw in words:
        w=raw.lower()
        if w in BANDS and band is None:band=w
        elif raw.upper() in MODES and chosen is None:chosen=raw.upper()
        elif re.fullmatch(r"[1-9][0-9]?",w) and not page_seen:
            page=int(w);page_seen=True
            if page>40:raise HamError("Page must be 1–40")
        else:raise HamError("Use [band] [mode] [page], e.g. 20m CW 2")
    return band,chosen,page

def matches(freq,mode,band,wanted):
    if band and not BANDS[band][0]<=freq<=BANDS[band][1]:return False
    if wanted=="SSB" and mode in ("USB","LSB"):return True
    return not wanted or mode==wanted

def valid_call(call):
    s=clean(call,32).upper()
    return s if re.fullmatch(r"[A-Z0-9]+(?:/[A-Z0-9]+)*",s) and 3<=len(s)<=24 and any(c.isdigit() for c in s) and any(c.isalpha() for c in s) else ""

def spot_rows(client,kind,words,now=None):
    now=now or datetime.now(timezone.utc)
    band,mode,page=parse_filters(words,kind.upper() if kind in ("ft8","ft4") else None)
    spots=[]
    if kind=="pota":
        data=client.get(POTA,60,throttle="pota",interval=60,failure_ttl=60)
        if not isinstance(data,list):raise HamError("Unexpected POTA response")
        for row in data:
            if not isinstance(row,dict):continue
            call=valid_call(row.get("activator"))
            d=utc(row.get("spotTime"))
            if not call or not recent(d,now,2) or row.get("invalid"):continue
            if re.search(r"\bQRT\b",clean(row.get("comments"),200),re.I):continue
            try:
                if row.get("expire") is not None and numeric(row["expire"])<=0:continue
                f=numeric(row.get("frequency"))/1000
            except HamError:continue
            m=clean(row.get("mode"),12).upper() or "?"
            if not 0<f<=300000 or not matches(f,m,band,mode):continue
            ref=clean(row.get("reference"),20)
            title=clean(row.get("name") or row.get("parkName"),60)
            spots.append((d,f"{call} | {f:.5f} MHz | {m} | {ref} {title}".strip()))
        source="Parks on the Air (POTA)"
    else:
        # One shared snapshot for every filter, respecting the keyless IP limit.
        data=client.get(SPOTS+"?limit=200",60,throttle="spottedham",interval=60,failure_ttl=60)
        if not isinstance(data,dict) or data.get("ok") is not True or not isinstance(data.get("spots"),list):
            raise HamError("Unexpected SpottedHam response")
        for row in data["spots"]:
            if not isinstance(row,dict):continue
            src=clean(row.get("source"),12).lower()
            if kind=="dx" and src!="cluster" or kind=="sota" and src!="sota":continue
            call=valid_call(row.get("callsign"))
            d=utc(row.get("spotted_utc"))
            if not call or not recent(d,now,12):continue
            try:f=numeric(row.get("frequency_mhz"))
            except HamError:continue
            m=clean(row.get("mode"),12).upper() or "?"
            if not 0<f<=300000 or not matches(f,m,band,mode):continue
            if re.search(r"\bQRT\b",clean(row.get("comment"),200),re.I):continue
            ref=clean(row.get("ref"),20)
            link="https://www.spottedham.com/?q="+quote(call,safe="")
            spots.append((d,f"{call} | {f:.5f} MHz | {m} | {ref or src.upper()} | {link}"))
        source="SpottedHam.com | https://www.spottedham.com/"
    spots.sort(key=lambda x:x[0],reverse=True)
    spots=spots[:200]
    total=len(spots)
    pages=max(1,math.ceil(total/5))
    if page>pages:raise HamError(f"Only {pages} page(s) in current snapshot")
    output=[f"{total} matching recent spots | Page {page}/{pages} | {source}"]
    output.extend(f"{line} | {d.strftime('%m-%d %H:%M')} UTC" for d,line in spots[(page-1)*5:page*5])
    if not spots:output.append("No matching spots in current snapshot; not evidence the band is closed.")
    if page<pages:output.append(f"Next: !ham {kind}"+(f" {band}" if band else "")+(f" {mode}" if mode and kind not in ("ft8","ft4") else "")+f" {page+1}")
    return output

def psk(client,call,mode="FT8",now=None):
    now=now or datetime.now(timezone.utc)
    call=valid_call(call)
    if not call:raise HamError("Enter a valid station callsign")
    mode=mode.upper()
    if mode not in ("FT8","FT4","PSK31","JS8"):raise HamError("Mode: FT8, FT4, PSK31 or JS8")
    url=PSK+"?"+urlencode({"senderCallsign":call,"mode":mode,"flowStartSeconds":-3600,"rptlimit":100,"rronly":1,"noactive":1})
    data=client.get(url,300,xml=True,throttle="psk",interval=300,failure_ttl=300)
    if data.tag!="receptionReports":raise HamError("Unexpected PSK Reporter response")
    records=[]
    for row in data.findall(".//receptionReport"):
        a=row.attrib
        if a.get("senderCallsign","").upper()!=call or a.get("mode",mode).upper()!=mode:continue
        try:
            date=datetime.fromtimestamp(numeric(a.get("flowStartSeconds")),timezone.utc)
            f=numeric(a.get("frequency"))/1e6
        except (HamError,ValueError,OverflowError,OSError):continue
        receiver=valid_call(a.get("receiverCallsign"))
        if not receiver or not recent(date,now,1) or not 0<f<=300000:continue
        snr=clean(a.get("sNR") or a.get("snr"),8)
        records.append((date,f"{receiver} | {f:.5f} MHz | {mode}"+(f" | SNR: {snr} dB" if re.fullmatch(r"-?\d+",snr) else "")))
    records.sort(reverse=True)
    return [f"{call} | {len(records)} reports returned (last hour, max 100) | PSK Reporter"]+[f"{line} | {d.strftime('%m-%d %H:%M')} UTC" for d,line in records[:5]]

def alerts(client,now=None):
    now=now or datetime.now(timezone.utc)
    data=client.get(NOAA+"alerts.json",300)
    if not isinstance(data,list):raise HamError("Unexpected NOAA alert response")
    notices=[]
    for row in data:
        if not isinstance(row,dict):continue
        d=utc(row.get("issue_datetime"))
        if not recent(d,now,72):continue
        for line in str(row.get("message","")).splitlines():
            if re.match(r"^(?:CONTINUED |EXTENDED |CANCELLED |CANCELED )?(?:WARNING|ALERT|WATCH|SUMMARY|CANCELLATION):",line,re.I):
                notices.append((d,clean(line,180)));break
    notices.sort(reverse=True)
    return ["Recent messages issued in the past 72h (not necessarily still active) | NOAA SWPC"]+([f"{d.strftime('%m-%d %H:%M')} UTC | {line}" for d,line in notices[:4]] or ["No matching recent notices returned."])
