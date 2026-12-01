"""Worldwide time zone lookups using Open-Meteo geocoding and GeoNames data."""

from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime, time as clock_time, timezone
from http.client import HTTPException
import json
import re
import shlex
import threading
import time
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from supybot import callbacks, ircutils
from supybot.commands import optional, wrap


API = "https://geocoding-api.open-meteo.com/v1/search"
CACHE_SECONDS = 86_400
CACHE_LIMIT = 128
RESPONSE_LIMIT = 96 * 1024
USAGE = "Use !tz Tokyo, !tz 8pm New York -> London, or !tz 20:00 New_York London."
CONVERSION = re.compile(
    r"^(?:(\d{4}-\d{2}-\d{2})\s+)?(\d{1,2})(?::(\d{2}))?(?:\s*(am|pm))?(?=\s|$)\s*(.*)$",
    re.IGNORECASE,
)
ZONE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_+\-]*(?:/[A-Za-z0-9_+\-]+)+")


@dataclass(frozen=True)
class Location:
    label: str
    zone: ZoneInfo


def clean_label(value):
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", value).split())[:64] if isinstance(value, str) else ""


def key(value):
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(character for character in decomposed if character.isalnum())


def city_label(row, detailed=False):
    parts = [clean_label(row.get("name"))]
    country = clean_label(row.get("country"))
    region = clean_label(row.get("admin1"))
    if region and (detailed or row.get("country_code") in {"US", "CA"}) and region not in (parts[0], country):
        parts.append(region)
    if country and country != parts[0]:
        parts.append(country)
    return ", ".join(parts)


def geocode(city):
    request = Request(API + "?" + urlencode({"name": city, "count": 20, "language": "en", "format": "json"}),
                      headers={"Accept": "application/json", "User-Agent": "SystemHalt-Flux-Tz/1.0"})
    with urlopen(request, timeout=6) as response:
        body = response.read(RESPONSE_LIMIT + 1)
    if len(body) > RESPONSE_LIMIT:
        raise ValueError("Geocoding response exceeded the size limit.")
    payload = json.loads(body)
    if not isinstance(payload, dict) or payload.get("error"):
        raise ValueError("Invalid geocoding response.")
    results = payload.get("results", [])
    if not isinstance(results, list):
        raise ValueError("Invalid list of geocoding results.")
    return results


def select_city(rows, query):
    candidates = []
    for row in rows:
        if not isinstance(row, dict) or not clean_label(row.get("name")):
            continue
        zone_name = row.get("timezone")
        if not isinstance(zone_name, str):
            continue
        try:
            zone = ZoneInfo(zone_name)
        except (ZoneInfoNotFoundError, ValueError):
            continue
        candidates.append((row, zone))
    if not candidates:
        raise LookupError("City not found. Try adding its region or country, such as Paris, France.")

    city = key(query.split(",", 1)[0])
    exact = [(row, zone) for row, zone in candidates if key(row["name"]) == city]
    candidates = exact or candidates
    populated_places = [(row, zone) for row, zone in candidates
                       if str(row.get("feature_code", "")).startswith("PPL")]
    candidates = populated_places or candidates

    def population(candidate):
        value = candidate[0].get("population")
        return value if isinstance(value, int) else 0

    if exact or len(candidates) == 1:
        candidates.sort(key=population, reverse=True)
    top, zone = candidates[0]
    other_zones = [(row, other_zone) for row, other_zone in candidates[1:] if other_zone != zone]
    if other_zones:
        largest_other = max(population(candidate) for candidate in other_zones)
        if not exact or population(candidates[0]) < max(50_000, largest_other * 10):
            labels = list(dict.fromkeys(city_label(row, detailed=True) for row, _ in candidates))
            examples = " | ".join(labels[:3])
            raise LookupError(f"Several cities match. Add a region or country. Try {examples}.")
    return Location(city_label(top), zone)


def parse_conversion(query):
    match = CONVERSION.fullmatch(query)
    if not match:
        return None
    day, hour, minute, meridiem, route = match.groups()
    hour, minute = int(hour), int(minute or 0)
    if meridiem:
        if not 1 <= hour <= 12:
            raise LookupError("Use 1–12 with AM or PM.")
        hour = hour % 12 + (12 if meridiem.casefold() == "pm" else 0)
    try:
        clock = clock_time(hour, minute)
        day = date.fromisoformat(day) if day else None
        cities = route.split("->") if "->" in route else shlex.split(route)
    except ValueError as error:
        raise LookupError("Use a valid time and, if supplied, a date in YYYY-MM-DD format.") from error
    if len(cities) != 2 or any(not city.strip() for city in cities):
        raise LookupError(USAGE)
    source, target = (city.strip() for city in cities)
    return day, clock, source, target


def source_instants(day, clock, zone):
    wall_time = datetime.combine(day, clock)
    instants = []
    for fold in (0, 1):
        instant = wall_time.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == wall_time and instant not in instants:
            instants.append(instant)
    return instants


def format_local(location, instant):
    local = instant.astimezone(location.zone)
    offset = local.strftime("%z")
    offset = f"{offset[:3]}:{offset[3:5]}"
    clock = local.strftime("%I:%M %p").lstrip("0")
    stamp = ircutils.bold(ircutils.mircColor(clock, "teal"))
    return f"{ircutils.bold(location.label)}: {local:%a %b %d %Y}, {stamp} {local:%Z} (UTC{offset})"


class Tz(callbacks.Plugin):
    """Show the local time in any city or convert between two time zones."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.Lock()
        self._cache = OrderedDict()

    def _location(self, city):
        if city.casefold() in {"utc", "gmt"}:
            return Location("UTC", ZoneInfo("UTC"))
        if ZONE_NAME.fullmatch(city):
            try:
                return Location(clean_label(city), ZoneInfo(city))
            except ZoneInfoNotFoundError as error:
                raise LookupError("Time zone not found. Try a city or an IANA name such as Asia/Tokyo.") from error
        search = " ".join(city.replace("_", " ").split())
        if not 2 <= len(search) <= 100:
            raise LookupError("Enter a city name between 2 and 100 characters.")
        cache_key = search.casefold()
        with self._lock:
            expires, location = self._cache.get(cache_key, (0, None))
            if time.monotonic() >= expires:
                location = select_city(geocode(search), search)
                self._cache[cache_key] = (time.monotonic() + CACHE_SECONDS, location)
            self._cache.move_to_end(cache_key)
            if len(self._cache) > CACHE_LIMIT:
                self._cache.popitem(last=False)
        return location

    def tz(self, irc, msg, args, query):
        """<city> | [YYYY-MM-DD] <time> <source city> -> <target city>

        Shows a city's local time or converts a time between cities worldwide.
        """
        if not query or not query.strip():
            irc.reply(USAGE)
            return
        try:
            conversion = parse_conversion(query.strip())
            now = datetime.now(timezone.utc)
            if conversion is None:
                irc.reply(format_local(self._location(query.strip()), now))
                return
            day, clock, source, target = conversion
            source, target = self._location(source), self._location(target)
            day = day or now.astimezone(source.zone).date()
            instants = source_instants(day, clock, source.zone)
            if not instants:
                irc.reply(f"That local time does not occur in {source.label} on {day} because the clocks change.")
                return
            for instant in instants:
                prefix = "Clock change, one of two matches: " if len(instants) == 2 else ""
                irc.reply(f"{prefix}{format_local(source, instant)} -> {format_local(target, instant)}")
        except LookupError as error:
            irc.reply(str(error))
        except OverflowError:
            irc.reply("That date is outside the supported time conversion range.")
        except (HTTPException, OSError, ValueError) as error:
            self.log.warning("Time zone lookup failed (%s).", type(error).__name__)
            irc.reply("City lookup is temporarily unavailable. You can still convert with IANA zones.")

    tz = wrap(tz, [optional("text")])


Class = Tz
