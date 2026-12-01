"""Display public WHO Disease Outbreak News headlines and official links."""

from datetime import datetime, timezone
from html import unescape
from http.client import HTTPException
import json
import re
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from supybot import callbacks, ircutils
from supybot.commands import optional, wrap


INDEX = "https://www.who.int/emergencies/disease-outbreak-news"
API = "https://www.who.int/api/default/diseaseoutbreaknews?" + urlencode({
    "$orderby": "PublicationDate desc",
    "$top": 8,
    "$select": "Title,PublicationDate,UrlName",
})
NOTICE_ID = re.compile(r"[0-9]{4}-DON[0-9]+", re.IGNORECASE)
NOTICE_LIMIT = 3
RESPONSE_LIMIT = 64 * 1024
CACHE_SECONDS = 300
RETRY_SECONDS = 60
MAX_CACHED_AGE = 3600


def parse_notices(payload):
    rows = payload.get("value") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError("WHO response contained no bulletin list.")
    notices = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title, stamp, slug = (row.get(field) for field in ("Title", "PublicationDate", "UrlName"))
        if not all(isinstance(value, str) for value in (title, stamp, slug)):
            continue
        if not NOTICE_ID.fullmatch(slug):
            continue
        title = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", unescape(title)).split())
        if not title:
            continue
        try:
            published = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            continue
        if published.tzinfo is None:
            continue
        notices.append((published.astimezone(timezone.utc), title, slug))
    if rows and not notices:
        raise ValueError("WHO response contained no usable bulletin records.")

    top = []
    seen = set()
    for notice in sorted(notices, key=lambda notice: notice[0], reverse=True):
        slug = notice[2].casefold()
        if slug not in seen:
            seen.add(slug)
            top.append(notice)
        if len(top) == NOTICE_LIMIT:
            break
    return tuple(top)


def fetch_notices():
    request = Request(API, headers={"Accept": "application/json", "User-Agent": "SystemHalt-Flux-WhoAlerts/1.0"})
    with urlopen(request, timeout=8) as response:
        body = response.read(RESPONSE_LIMIT + 1)
    if len(body) > RESPONSE_LIMIT:
        raise ValueError("WHO response exceeded the size limit.")
    return parse_notices(json.loads(body))


def shorten(title, byte_limit):
    data = title.encode("utf-8")
    if len(data) <= byte_limit:
        return title
    return data[:byte_limit - 3].decode("utf-8", errors="ignore").rstrip() + "..."


def format_link(url):
    return f"\x0312{url}\x03"


class WhoAlerts(callbacks.Plugin):
    """List the latest public WHO Disease Outbreak News bulletins."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.Lock()
        self._notices = ()
        self._fetched_at = 0
        self._retry_at = 0
        self._stale = False

    def _lookup(self):
        with self._lock:
            now = time.monotonic()
            if now >= self._retry_at:
                try:
                    self._notices = fetch_notices()
                except (HTTPException, OSError, ValueError, OverflowError) as error:
                    self.log.warning("WHO Disease Outbreak News lookup failed (%s).", type(error).__name__)
                    self._stale = True
                    self._retry_at = time.monotonic() + RETRY_SECONDS
                else:
                    self._fetched_at = time.monotonic()
                    self._retry_at = self._fetched_at + CACHE_SECONDS
                    self._stale = False
            if self._stale and (not self._notices or time.monotonic() - self._fetched_at >= MAX_CACHED_AGE):
                return None, True
            return self._notices, self._stale

    def whoalerts(self, irc, msg, args, number):
        """[1|2|3]

        Lists the three latest public WHO bulletins, or links to one bulletin by number.
        """
        if number is not None and not 1 <= number <= NOTICE_LIMIT:
            irc.reply("Use !whoalerts or select a bulletin with !whoalerts 1, 2, or 3.")
            return
        notices, stale = self._lookup()
        if notices is None:
            irc.reply(f"WHO Disease Outbreak News is temporarily unavailable. {format_link(INDEX)}")
            return
        if not notices:
            irc.reply(f"WHO returned no Disease Outbreak News bulletins. {format_link(INDEX)}")
            return
        heading = ircutils.bold(ircutils.mircColor("WHO Outbreak News", "teal"))
        if stale:
            heading += " [cached]"
        if number is not None:
            if number > len(notices):
                irc.reply(f"Only {len(notices)} WHO bulletins are available. Try !whoalerts.")
                return
            published, title, slug = notices[number - 1]
            title = ircutils.bold(shorten(title, 155))
            link = format_link(f"{INDEX}/item/{slug}")
            irc.reply(f"{heading}: {published:%b %d %Y} {title} | {link}")
            return
        parts = [
            f"{index}) {published:%b %d %Y} {ircutils.bold(shorten(title, 76))}"
            for index, (published, title, _) in enumerate(notices, 1)
        ]
        irc.reply(f"{heading}: " + " | ".join(parts) + f" | {format_link(INDEX)}")

    whoalerts = wrap(whoalerts, [optional("int")])


Class = WhoAlerts
