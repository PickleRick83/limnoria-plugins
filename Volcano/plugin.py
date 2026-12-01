"""Show the latest published notices from the USGS Volcano Hazards Program."""

from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPException
import json
import re
import threading
import time
import unicodedata
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from supybot import callbacks, ircutils
from supybot.commands import optional, wrap

from . import world


API_ROOT = "https://volcanoes.usgs.gov/vsc/api/"
NEWEST = "hansApi/newest"
RESPONSE_LIMIT = 4 * 1024 * 1024
CACHE_SECONDS = 180
CATALOG_CACHE_SECONDS = 86_400
REPORT_CACHE_SECONDS = 900
DISPLAY_LIMIT = 5
WORLD_ALIASES = {"fuji": "fujisan", "sakurajima": "aira"}
OBSERVATORIES = {
    "avo": "Alaska Volcano Observatory",
    "calvo": "California Volcano Observatory",
    "cvo": "Cascades Volcano Observatory",
    "hvo": "Hawaiian Volcano Observatory",
    "nmi": "Northern Mariana Islands",
    "yvo": "Yellowstone Volcano Observatory",
}
AVIATION_COLORS = {"GREEN": "green", "YELLOW": "yellow", "ORANGE": "orange", "RED": "red"}
NOTICE_DATE = re.compile(r"^DOI-USGS-[A-Z]+-(.+)$", re.IGNORECASE)
PROVIDER_ERRORS = (HTTPException, OSError, ValueError, OverflowError)


@dataclass(frozen=True)
class Notice:
    name: str
    alert_level: str
    aviation_code: str
    published_at: datetime | None
    has_time: bool


def clean_text(value, limit=72):
    if not isinstance(value, str):
        return ""
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", value).split())[:limit]


def search_key(value):
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(character for character in decomposed if character.isascii() and character.isalnum())


def volcano_name(row):
    return clean_text(row.get("vName") or row.get("volcanoName") or row.get("name"))


def volcano_number(row):
    value = str(row.get("vnum") or row.get("volcanoNumber") or "")
    return value if re.fullmatch(r"[0-9]{6}", value) else ""


def records(payload):
    if isinstance(payload, dict):
        payload = [payload] if payload else []
    if not isinstance(payload, list):
        raise ValueError("Expected a USGS object or list.")
    if any(not isinstance(row, dict) for row in payload):
        raise ValueError("USGS list contains invalid entries.")
    return payload


def parse_time(row, notice_id):
    sent = clean_text(row.get("sentUtc"))
    stamp = None
    if sent:
        try:
            stamp = datetime.fromisoformat(sent.replace("Z", "+00:00"))
            stamp = stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp
            stamp = stamp.astimezone(timezone.utc)
            if len(sent) > 10:
                return stamp, True
        except ValueError:
            pass
    match = NOTICE_DATE.fullmatch(notice_id)
    if match:
        try:
            issued = datetime.fromisoformat(match[1].replace("Z", "+00:00"))
            issued = issued.replace(tzinfo=timezone.utc) if issued.tzinfo is None else issued
            issued = issued.astimezone(timezone.utc)
            if stamp is None:
                return issued, True
            if stamp.date() == issued.date():
                return issued, False
        except ValueError:
            pass
    return stamp, False


def parse_notices(payload, number=None, fallback_name=""):
    notices = []
    seen = set()
    for row in records(payload):
        notice_id = clean_text(row.get("noticeId"), 128)
        if not notice_id or notice_id in seen:
            continue
        row_number = volcano_number(row)
        if number and row_number and row_number != number:
            continue
        sections = row.get("noticeSections")
        sections = [part for part in sections if isinstance(part, dict)] if isinstance(sections, list) else []
        names = {volcano_name(part) for part in sections if volcano_name(part)}
        if number:
            section = next((part for part in sections if volcano_number(part) == number), None)
            if section is None and len(sections) == 1 and not volcano_number(sections[0]):
                section = sections[0]
        else:
            section = sections[0] if len(sections) == 1 else None

        name = volcano_name(section or row) or volcano_name(row) or fallback_name
        if len(names) == 1 and not name:
            name = next(iter(names))
        if not name:
            obs = clean_text(row.get("obs"), 12).casefold()
            name = OBSERVATORIES.get(obs, obs.upper() or "USGS observatory")

        if section is not None:
            status = section
        elif number and sections and row_number != number:
            status = {}
        else:
            status = row
        level = clean_text(status.get("alertLevel") or status.get("noticeHighestAlertLevel"), 20)
        aviation = clean_text(status.get("colorCode") or status.get("noticeHighestColorCode"), 20)
        if not number and status is not row and not (level or aviation):
            level = clean_text(row.get("noticeHighestAlertLevel"), 20)
            aviation = clean_text(row.get("noticeHighestColorCode"), 20)
        published_at, has_time = parse_time(row, notice_id)
        notices.append(Notice(name, level.upper(), aviation.upper(), published_at, has_time))
        seen.add(notice_id)

    oldest = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(notices, key=lambda notice: notice.published_at or oldest, reverse=True)


def fetch_json(endpoint):
    request = Request(API_ROOT + endpoint, headers={
        "Accept": "application/json",
        "User-Agent": "SystemHalt-Flux-Volcano/1.0",
    })
    with urlopen(request, timeout=8) as response:
        if response.status == 204:
            return []
        body = response.read(RESPONSE_LIMIT + 1)
    if len(body) > RESPONSE_LIMIT:
        raise ValueError("USGS volcano response exceeded the size limit.")
    return json.loads(body)


def format_notice(notice):
    status = " / ".join(value for value in (notice.alert_level, notice.aviation_code) if value)
    status = status or "status not listed"
    color = AVIATION_COLORS.get(notice.aviation_code)
    if color:
        status = ircutils.mircColor(status, color)
    line = f"{ircutils.bold(notice.name)}: {ircutils.bold(status)}"
    if notice.published_at:
        date_format = "%b %d %Y %H:%M UTC" if notice.has_time else "%b %d %Y UTC"
        line += f" ({notice.published_at:{date_format}})"
    return line


class Volcano(callbacks.Plugin):
    """Look up global volcano activity and U.S. volcano notices."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.Lock()
        self._cache = {}

    def _get(self, endpoint, parse, ttl=CACHE_SECONDS, fetcher=fetch_json):
        with self._lock:
            expires, value = self._cache.get(endpoint, (0, None))
            if time.monotonic() < expires:
                return value
            value = parse(fetcher(endpoint))
            if len(self._cache) >= 64 and endpoint not in self._cache:
                self._cache.pop(next(iter(self._cache)))
            self._cache[endpoint] = (time.monotonic() + ttl, value)
            return value

    def _resolve_name(self, selection):
        catalog = self._catalog()
        if selection in catalog:
            return catalog[selection]
        key = search_key(re.sub(r"^(?:mount|mt\.?)\s+", "", selection, flags=re.IGNORECASE))
        key = WORLD_ALIASES.get(key, key)
        matches = [entry for entry in catalog.values() if search_key(entry.name) == key]
        if len(matches) > 1:
            numbers = ", ".join(f"{entry.number} ({clean_text(entry.country, 30)})" for entry in matches[:5])
            raise LookupError(f"More than one volcano matches. Try a volcano number: {numbers}.")
        if not matches:
            raise LookupError("No match in the Smithsonian volcano catalog. Try Mount Fuji or a six-digit volcano number.")
        return matches[0]

    def _catalog(self):
        return self._get(world.CATALOG, world.parse_catalog, CATALOG_CACHE_SECONDS, world.fetch)

    def _weekly(self):
        return self._get(world.WEEKLY, world.parse_weekly, REPORT_CACHE_SECONDS, world.fetch)

    def _us(self, number=None, name=""):
        if number is None:
            notices = self._get(NEWEST, parse_notices)[:3]
        else:
            try:
                notices = self._get(f"hansApi/volcNewest/{number}",
                                    lambda payload: parse_notices(payload, number, name))[:1]
            except HTTPError as error:
                if error.code != 404:
                    raise
                notices = []
        return [format_notice(notice) for notice in notices]

    def _overview(self, active=False):
        if active:
            rows = self._get(world.ACTIVE, world.parse_active, REPORT_CACHE_SECONDS, world.fetch)
            try:
                catalog = self._catalog()
            except PROVIDER_ERRORS:
                catalog = {}
            summary = f"{len(rows)} continuing eruptions in the Smithsonian catalog"
            items = [(name, catalog[number].country if number in catalog else "",
                      f"last reported {date:%b %d, %Y}" if date else "continuing")
                     for date, number, name in rows[:DISPLAY_LIMIT]]
            url = world.ACTIVE_PAGE
        else:
            period, rows = self._weekly()
            erupting = [row for row in rows.values() if row[2] in world.ERUPTIVE_TYPES]
            summary = f"{len(erupting)} with eruptive activity, {clean_text(period, 42)}"
            items = [(name, country, "new" if kind.startswith("New") else "continuing")
                     for name, country, kind in erupting[:DISPLAY_LIMIT]]
            url = world.ROOT + "reports_weekly.cfm"
        replies = [summary]
        for name, country, status in items:
            details = ", ".join(filter(None, (clean_text(country, 24), status)))
            replies.append(f"{ircutils.bold(clean_text(name, 32))} ({details})")
        replies.append(url)
        return replies

    def _profile(self, selection):
        if search_key(selection) == "kilauea":
            entry = world.VolcanoRecord("332010", "Kīlauea", "United States", None)
        else:
            entry = self._resolve_name(selection)
        if "united states" in entry.country.casefold():
            try:
                notices = self._us(entry.number, entry.name)
                if notices:
                    return "USGS Volcano", notices
            except PROVIDER_ERRORS:
                self.log.warning("USGS lookup for volcano %s failed. Showing Smithsonian data.", entry.number)
        profile = f"{ircutils.bold(clean_text(entry.name))} ({clean_text(entry.country)})"
        try:
            period, reports = self._weekly()
        except PROVIDER_ERRORS:
            update = "weekly feed unavailable"
        else:
            row = reports.get(entry.number)
            update = clean_text(row[2], 44) if row else "no entry in weekly feed"
            update += f" ({clean_text(period, 42)})"
        if entry.last_eruption:
            year = entry.last_eruption
            historical_year = str(year) if year > 0 else f"{abs(year)} BCE"
            update += f"; catalog last eruption year {historical_year}"
        return "Smithsonian GVP", [f"{profile}: {update}", f"{world.ROOT}volcano.cfm?vn={entry.number}"]

    def volcano(self, irc, msg, args, selection):
        """[active|us|volcano name or six-digit number]

        Shows the weekly world report, continuing eruptions, or a volcano profile.
        """
        selection = (selection or "").strip()
        mode = selection.casefold()
        source = "Smithsonian / USGS"
        try:
            if mode in {"", "world"}:
                try:
                    replies = self._overview()
                except PROVIDER_ERRORS as error:
                    self.log.warning("Smithsonian weekly feed failed (%s).", type(error).__name__)
                    source = "Smithsonian GVP"
                    replies = self._overview(active=True)
                    replies[0] = "Weekly feed unavailable. " + replies[0]
            elif mode == "active":
                source = "Smithsonian GVP"
                replies = self._overview(active=True)
            elif mode == "us":
                source = "USGS Volcano"
                replies = self._us()
            else:
                source, replies = self._profile(selection)
        except LookupError as error:
            irc.reply(str(error))
            return
        except PROVIDER_ERRORS as error:
            self.log.warning("Volcano lookup failed (%s).", type(error).__name__)
            irc.reply("Volcano data is temporarily unavailable.")
            return

        if not replies:
            irc.reply("USGS returned no recent volcano notices.")
            return
        replies[0] = f"{ircutils.bold(ircutils.mircColor(source, 'teal'))}: {replies[0]}"
        irc.replies(replies, joiner=" | ")

    volcano = wrap(volcano, [optional("text")])


Class = Volcano
