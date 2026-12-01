"""Look up the three latest earthquakes of magnitude 1.0 or higher."""

from datetime import datetime, timezone
from http.client import HTTPException
import json
import math
import re
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from supybot import callbacks, ircutils
from supybot.commands import wrap


MIN_MAGNITUDE = 1.0
RESULT_LIMIT = 3
CACHE_SECONDS = 60
RETRY_SECONDS = 30
MAX_CACHED_AGE = 600
RESPONSE_LIMIT = 64 * 1024
USGS_QUERY = "https://earthquake.usgs.gov/fdsnws/event/1/query?" + urlencode({
    "format": "geojson",
    "eventtype": "earthquake",
    "minmagnitude": MIN_MAGNITUDE,
    "orderby": "time",
    "limit": RESULT_LIMIT,
})


def parse_events(payload):
    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list):
        raise ValueError("USGS response is missing its event list.")

    events = []
    for feature in features:
        properties = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(properties, dict) or properties.get("type") != "earthquake":
            continue
        magnitude = properties.get("mag")
        timestamp = properties.get("time")
        if type(magnitude) not in (int, float) or type(timestamp) is not int:
            continue
        if magnitude < MIN_MAGNITUDE or not math.isfinite(magnitude):
            continue
        occurred = datetime.fromtimestamp(timestamp / 1000, timezone.utc)
        place = properties.get("place")
        if isinstance(place, str):
            place = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", place).split())
            if len(place) > 75:
                place = place[:72].rstrip() + "..."
        else:
            place = None
        events.append((occurred, magnitude, place or "location unavailable"))

    if features and not events:
        raise ValueError("USGS response contained no valid earthquake records.")
    events.sort(key=lambda event: event[0], reverse=True)
    return tuple(events[:RESULT_LIMIT])


def fetch_events():
    request = Request(USGS_QUERY, headers={
        "Accept": "application/json, application/geo+json",
        "User-Agent": "SystemHalt-Flux-Quake/1.0",
    })
    with urlopen(request, timeout=8) as response:
        body = response.read(RESPONSE_LIMIT + 1)
    if len(body) > RESPONSE_LIMIT:
        raise ValueError("USGS response exceeded the size limit.")
    return parse_events(json.loads(body))


class Quake(callbacks.Plugin):
    """Show the three newest earthquakes from the USGS catalog."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.Lock()
        self._events = None
        self._fetched_at = 0
        self._retry_at = 0
        self._stale = False

    def _lookup(self):
        with self._lock:
            now = time.monotonic()
            if now >= self._retry_at:
                try:
                    self._events = fetch_events()
                except (HTTPException, OSError, ValueError, OverflowError) as error:
                    self.log.warning("USGS earthquake lookup failed (%s).", type(error).__name__)
                    self._stale = True
                    self._retry_at = time.monotonic() + RETRY_SECONDS
                else:
                    self._fetched_at = time.monotonic()
                    self._retry_at = self._fetched_at + CACHE_SECONDS
                    self._stale = False

            if self._stale and time.monotonic() - self._fetched_at >= MAX_CACHED_AGE:
                return None, True
            return self._events, self._stale

    def quake(self, irc, msg, args):
        """Shows the three newest USGS earthquakes worldwide at magnitude 1.0 or higher."""
        events, stale = self._lookup()
        if events is None or (stale and not events):
            irc.reply("USGS earthquake data is temporarily unavailable.")
            return
        if not events:
            irc.reply("USGS returned no earthquakes at magnitude 1.0 or higher.")
            return

        replies = []
        for occurred, magnitude, place in events:
            displayed_magnitude = f"{magnitude:.2f}".removesuffix("0")
            magnitude_label = ircutils.bold(ircutils.mircColor(f"M{displayed_magnitude}", "orange"))
            replies.append(f"{magnitude_label} {ircutils.bold(place)} ({occurred:%b %d %H:%M} UTC)")
        source = "USGS [cached]" if stale else "USGS"
        source_label = ircutils.bold(ircutils.mircColor(source, "teal"))
        replies[0] = f"{source_label}: {replies[0]}"
        irc.replies(replies, joiner=" | ")

    quake = wrap(quake)


Class = Quake
