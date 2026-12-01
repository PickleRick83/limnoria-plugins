"""Structured worldwide activity data from the Smithsonian GVP."""

from dataclasses import dataclass
from datetime import date
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree


ROOT = "https://volcano.si.edu/"
WEEKLY = ROOT + "news/WeeklyVolcanoRSS.xml"
ACTIVE_PAGE = ROOT + "gvp_currenteruptions.cfm"
WFS = "https://webservices.volcano.si.edu/geoserver/GVP-VOTW/wfs?"


def wfs_url(layer, properties, **filters):
    return WFS + urlencode({
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": f"GVP-VOTW:{layer}",
        "outputFormat": "application/json",
        "propertyName": properties,
        **filters,
    })


CATALOG = wfs_url(
    "Smithsonian_VOTW_Holocene_Volcanoes",
    "Volcano_Number,Volcano_Name,Country,Last_Eruption_Year",
)
ACTIVE = wfs_url(
    "Smithsonian_VOTW_Holocene_Eruptions",
    "Volcano_Number,Volcano_Name,Activity_Type,EndDateYearModifier,EndDateYear,EndDateMonth,EndDateDay",
    CQL_FILTER="EndDateYearModifier = '>' AND Activity_Type = 'Confirmed Eruption'",
)
WEEKLY_TITLE = re.compile(r"^(.+) \(([^()]*)\) - Report for (.+) - (.+)$")
ERUPTIVE_TYPES = {"New Eruptive Activity", "Continuing Eruptive Activity"}


@dataclass(frozen=True)
class VolcanoRecord:
    number: str
    name: str
    country: str
    last_eruption: int | None


def fetch(url):
    request = Request(url, headers={"User-Agent": "SystemHalt-Flux-Volcano/1.1.1"})
    with urlopen(request, timeout=8) as response:
        max_bytes = 2 * 1024 * 1024
        body = response.read(max_bytes + 1)
    if len(body) > max_bytes:
        raise ValueError("Smithsonian response exceeded the size limit.")
    return body


def parse_weekly(document):
    try:
        channel = ElementTree.fromstring(document).find("channel")
    except ElementTree.ParseError as error:
        raise ValueError("Smithsonian weekly RSS was invalid.") from error
    if channel is None:
        raise ValueError("Smithsonian weekly RSS channel was missing.")
    rows = {}
    period = None
    for item in channel.findall("item"):
        title = " ".join(item.findtext("title", "").split())
        match = WEEKLY_TITLE.fullmatch(title)
        number = re.search(r"#vn_([0-9]{6})$", item.findtext("guid", "").strip())
        if not match or not number:
            continue
        name, country, report_period, kind = match.groups()
        if period is None:
            period = report_period
        if report_period == period:
            rows[number[1]] = (name, country, kind)
    if not rows:
        raise ValueError("Smithsonian weekly RSS contained no usable entries.")
    return period, rows


def parse_active(document):
    payload = json.loads(document)
    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list):
        raise ValueError("Smithsonian continuing eruptions data was missing.")
    rows = []
    for feature in features:
        row = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(row, dict) or row.get("EndDateYearModifier") != ">":
            continue
        number = str(row.get("Volcano_Number", ""))
        name = row.get("Volcano_Name")
        if not re.fullmatch(r"[0-9]{6}", number) or not isinstance(name, str):
            continue
        try:
            last_seen = date(row["EndDateYear"], row["EndDateMonth"], row["EndDateDay"])
        except (KeyError, TypeError, ValueError):
            last_seen = None
        rows.append((last_seen, number, name))
    if features and not rows:
        raise ValueError("Smithsonian returned no usable eruption records.")
    rows.sort(key=lambda row: (row[0] or date.min, row[2]), reverse=True)
    return rows


def parse_catalog(document):
    payload = json.loads(document)
    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list):
        raise ValueError("Smithsonian volcano catalog was missing.")
    entries = {}
    for feature in features:
        row = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(row, dict):
            continue
        number = str(row.get("Volcano_Number", ""))
        name = row.get("Volcano_Name")
        country = row.get("Country")
        year = row.get("Last_Eruption_Year")
        if re.fullmatch(r"[0-9]{6}", number) and isinstance(name, str) and isinstance(country, str):
            entries[number] = VolcanoRecord(number, name, country, year if type(year) is int else None)
    if not entries:
        raise ValueError("Smithsonian volcano catalog contained no names.")
    return entries
