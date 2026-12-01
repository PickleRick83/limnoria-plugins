"""Report the latest measured total magnetic field at three observatories."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
import math
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from supybot import callbacks, ircutils
from supybot.commands import wrap


HAPI_ROOT = "https://imag-data.bgs.ac.uk/GIN_V1/hapi/"
STATIONS = (
    ("BOU", "Boulder, USA"),
    ("BEL", "Belsk, Poland"),
    ("CNB", "Canberra, Australia"),
)
FIELD = "Field_Magnitude"
RESPONSE_LIMIT = 96 * 1024
CACHE_SECONDS = 60
LOOKBACK = timedelta(hours=2)
DELAY_THRESHOLD = timedelta(minutes=30)


def hapi_get(resource, parameters):
    request = Request(HAPI_ROOT + resource + "?" + urlencode(parameters), headers={
        "Accept": "application/json",
        "User-Agent": "SystemHalt-Flux-Geomag/1.0",
    })
    with urlopen(request, timeout=6) as response:
        data = response.read(RESPONSE_LIMIT + 1)
    if len(data) > RESPONSE_LIMIT:
        raise ValueError("INTERMAGNET response exceeded the size limit.")
    payload = json.loads(data)
    status = payload.get("status") if isinstance(payload, dict) else None
    if not isinstance(status, dict) or status.get("code") != 1200:
        raise ValueError("INTERMAGNET returned no usable data.")
    return payload


def utc_datetime(value):
    if not isinstance(value, str):
        raise ValueError("Missing INTERMAGNET timestamp.")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("INTERMAGNET timestamp must include a time zone.")
    return stamp.astimezone(timezone.utc)


def latest_reading(payload):
    parameters = payload.get("parameters")
    rows = payload.get("data")
    if not isinstance(parameters, list) or not isinstance(rows, list):
        raise ValueError("Missing INTERMAGNET header or observations.")
    for field_index, parameter in enumerate(parameters):
        if isinstance(parameter, dict) and parameter.get("name") == FIELD:
            if field_index == 0 or parameter.get("units") != "nT":
                raise ValueError("Unexpected INTERMAGNET field metadata.")
            fill = float(parameter.get("fill") or "99999.0")
            break
    else:
        raise ValueError("No total magnetic field in the response.")

    latest = None
    for row in rows:
        if not isinstance(row, list) or len(row) <= field_index:
            continue
        value = row[field_index]
        if type(value) not in (int, float) or value <= 0 or not math.isfinite(value) or value == fill:
            continue
        try:
            stamp = utc_datetime(row[0])
        except ValueError:
            continue
        if latest is None or stamp > latest[0]:
            latest = (stamp, value)
    return latest


def fetch_reading(station):
    dataset = f"{station}/best-avail/PT1M/xyzf"
    metadata = hapi_get("info", {"id": dataset})
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    stop = min(utc_datetime(metadata.get("stopDate")), now)
    start = max(stop - LOOKBACK, utc_datetime(metadata.get("startDate")))
    if start >= stop:
        return None
    payload = hapi_get("data", {
        "dataset": dataset,
        "start": start.isoformat().replace("+00:00", "Z"),
        "stop": stop.isoformat().replace("+00:00", "Z"),
        "parameters": FIELD,
        "format": "json",
        "include": "header",
    })
    return latest_reading(payload)


def format_reading(station, reading, now):
    code, name = station
    label = ircutils.bold(f"{name} ({code})")
    if reading is None:
        return f"{label}: unavailable"
    stamp, field = reading
    magnitude = ircutils.bold(ircutils.mircColor(f"{field:,.1f} nT", "teal"))
    delayed = ", delayed" if now - stamp >= DELAY_THRESHOLD else ""
    return f"{label}: {magnitude} ({stamp:%b %d %H:%M} UTC{delayed})"


class Geomag(callbacks.Plugin):
    """Show field strength from Boulder, Belsk, and Canberra."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.Lock()
        self._expires = 0
        self._readings = ()

    def _fetch_station(self, station):
        code, _ = station
        try:
            return fetch_reading(code)
        except (HTTPException, OSError, ValueError, OverflowError) as error:
            self.log.warning("INTERMAGNET lookup for %s failed (%s).", code, type(error).__name__)
            return None

    def _lookup(self):
        with self._lock:
            if time.monotonic() >= self._expires:
                with ThreadPoolExecutor(max_workers=len(STATIONS)) as executor:
                    self._readings = tuple(executor.map(self._fetch_station, STATIONS))
                self._expires = time.monotonic() + CACHE_SECONDS
            return self._readings

    def geomag(self, irc, msg, args):
        """Show the latest total geomagnetic field strength from three INTERMAGNET stations."""
        now = datetime.now(timezone.utc)
        replies = [
            format_reading(station, reading, now)
            for station, reading in zip(STATIONS, self._lookup())
        ]
        replies[0] = f"{ircutils.bold('INTERMAGNET')}: {replies[0]}"
        irc.replies(replies, joiner=" | ")

    geomag = wrap(geomag)


Class = Geomag
