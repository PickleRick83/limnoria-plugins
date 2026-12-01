"""Fetch U.S. GDP, inflation and employment observations from FRED."""

from collections import defaultdict
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from io import BytesIO, StringIO
from pathlib import Path
import re
import tempfile
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

from supybot import callbacks, conf, ircutils
from supybot.commands import optional, wrap


SERIES = ("GDPC1", "A191RL1Q225SBEA", "CPIAUCNS", "UNRATE", "PAYEMS")
FEED = "https://fred.stlouisfed.org/graph/fredgraph.csv?" + urlencode({"id": ",".join(SERIES)})
LIMIT = 1024 * 1024
CACHE_TTL = 900
RETRY_TTL = 90
GROUPS = ("gdp", "inflation", "jobs")
ALIASES = {"cpi": "inflation", "labor": "jobs", "employment": "jobs"}
USAGE = "Use !econ, !econ gdp 2024-Q2, !econ inflation 2024-06, or !econ jobs 2024-06."
DATA_ERRORS = (OSError, HTTPException, ValueError, csv.Error, InvalidOperation, BadZipFile, RuntimeError, KeyError)


def read_rows(body, series):
    rows = csv.DictReader(StringIO(body.decode("utf-8-sig"), newline=""))
    columns = set(rows.fieldnames or ())
    date_column = "observation_date" if "observation_date" in columns else "DATE"
    selected = columns.intersection(SERIES)
    if date_column not in columns or not selected:
        raise ValueError("Unexpected FRED columns.")
    for row in rows:
        period = date.fromisoformat(row.get(date_column) or "")
        if period.day != 1:
            raise ValueError("Expected monthly or quarterly observation dates.")
        for code in selected:
            entry = (row.get(code) or "").strip()
            if entry and entry != ".":
                value = Decimal(entry)
                if not value.is_finite() or abs(value) > Decimal("1000000000000"):
                    raise ValueError("Invalid FRED observation.")
                series[code][period] = value


def parse_download(body):
    if len(body) > LIMIT:
        raise ValueError("FRED download was too large.")
    series = defaultdict(dict)
    if body.startswith(b"PK\x03\x04"):
        with ZipFile(BytesIO(body)) as bundle:
            for filename in ("quarterly.csv", "monthly.csv"):
                info = bundle.getinfo(filename)
                if info.file_size > LIMIT:
                    raise ValueError("FRED data file was too large.")
                with bundle.open(info) as member:
                    content = member.read(LIMIT + 1)
                if len(content) > LIMIT:
                    raise ValueError("FRED data file was too large.")
                read_rows(content, series)
    else:
        read_rows(body, series)
    if any(not series.get(code) for code in SERIES):
        raise ValueError("FRED did not return all requested series.")
    return dict(series)


def fetch_download():
    request = Request(FEED, headers={"Accept": "application/zip, text/csv", "User-Agent": "SystemHalt-Flux-Econ/1.0"})
    with urlopen(request, timeout=9) as response:
        return response.read(LIMIT + 1)


def parse_command(text):
    parts = (text or "").lower().split()
    if not parts:
        return GROUPS, None
    group = ALIASES.get(parts[0], parts[0])
    if group not in GROUPS or len(parts) > 2:
        raise ValueError(USAGE)
    if len(parts) == 1:
        return (group,), None
    token = parts[1]
    quarter = re.fullmatch(r"([0-9]{4})-?q([1-4])", token)
    month = re.fullmatch(r"([0-9]{4})-([0-9]{2})(?:-([0-9]{2}))?", token)
    try:
        if group == "gdp" and quarter:
            year, number = map(int, quarter.groups())
            day = date(year, number * 3 - 2, 1)
        elif month:
            year, number, day_number = month.groups()
            day = date(int(year), int(number), int(day_number or "1"))
            month_start = ((day.month - 1) // 3) * 3 + 1 if group == "gdp" else day.month
            day = day.replace(month=month_start, day=1)
        else:
            raise ValueError(USAGE)
    except ValueError:
        raise ValueError(USAGE) from None
    return (group,), day


def previous(period, months):
    index = period.year * 12 + period.month - 1 - months
    year, month = divmod(index, 12)
    return date(year, month + 1, 1) if year > 0 else None


def last_period(series, *codes):
    return max(day for code in codes for day in series[code])


def gdp(series, period):
    period = period or last_period(series, "GDPC1", "A191RL1Q225SBEA")
    label = f"Real GDP {period.year} Q{(period.month - 1) // 3 + 1}"
    level = series["GDPC1"].get(period)
    growth = series["A191RL1Q225SBEA"].get(period)
    fields = []
    if level is not None:
        fields.append(f"${level / 1000:,.2f}T (chained USD, annual rate)")
    if growth is not None:
        fields.append(f"{growth:+.1f}% q/q annualized")
    return label, ", ".join(fields)


def inflation(series, period):
    cpi = series["CPIAUCNS"]
    period = period or max(cpi)
    label = f"CPI {period:%Y-%m}"
    current = cpi.get(period)
    base = cpi.get(previous(period, 12))
    if current is None:
        return label, ""
    fields = [f"{current:,.3f} index"]
    if base:
        fields.insert(0, f"{(current / base - 1) * 100:+.1f}% y/y")
    return label, ", ".join(fields)


def jobs(series, period):
    period = period or last_period(series, "UNRATE", "PAYEMS")
    label = f"Labor {period:%Y-%m}"
    rate = series["UNRATE"].get(period)
    payroll = series["PAYEMS"].get(period)
    prior = series["PAYEMS"].get(previous(period, 1))
    fields = []
    if rate is not None:
        fields.append(f"unemployment {rate:.1f}%")
    if payroll is not None:
        line = f"nonfarm payrolls {payroll / 1000:,.3f}M"
        if prior is not None:
            line += f" ({payroll - prior:+,.0f}K m/m)"
        fields.append(line)
    return label, ", ".join(fields)


FORMAT = {"gdp": gdp, "inflation": inflation, "jobs": jobs}


class Econ(callbacks.Plugin):
    """Look up the latest revised U.S. economic data by observation period."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.Lock()
        self._data = None
        self._deadline = 0
        self._cached = False
        self._path = Path(conf.supybot.directories.data.dirize("Econ-fred-download"))
        try:
            with self._path.open("rb") as saved:
                self._data = parse_download(saved.read(LIMIT + 1))
        except FileNotFoundError:
            pass
        except DATA_ERRORS:
            self.log.warning("Could not read the saved FRED observations.")

    def _save(self, body):
        with tempfile.NamedTemporaryFile(dir=self._path.parent, prefix=".econ-", delete=False) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(body)
                handle.close()
                temporary.replace(self._path)
            finally:
                temporary.unlink(missing_ok=True)

    def _observations(self):
        with self._lock:
            if time.monotonic() < self._deadline:
                return self._data, self._cached
            try:
                raw = fetch_download()
                data = parse_download(raw)
                if self._data and any(max(data[code]) < max(self._data[code]) for code in SERIES):
                    raise ValueError("FRED returned a download ending in an older period.")
            except DATA_ERRORS:
                self.log.warning("Could not refresh the U.S. economic series from FRED.")
                self._deadline = time.monotonic() + RETRY_TTL
                self._cached = True
                return self._data, True
            if data != self._data:
                try:
                    self._save(raw)
                except OSError:
                    self.log.warning("Could not save the FRED observations.")
            self._data = data
            self._deadline = time.monotonic() + CACHE_TTL
            self._cached = False
            return data, False

    def econ(self, irc, msg, args, text):
        """[gdp|inflation|jobs] [YYYY-MM|YYYY-Qn]

        Show the latest U.S. economic indicators or look up an observation period.
        """
        try:
            groups, period = parse_command(text)
        except ValueError as error:
            irc.error(str(error))
            return
        data, cached = self._observations()
        if data is None:
            irc.error("FRED data is temporarily unavailable.")
            return
        output = []
        for group in groups:
            label, value = FORMAT[group](data, period)
            title = ircutils.bold(ircutils.mircColor(label, "teal"))
            output.append(f"{title}: {value or 'no published observation'}")
        attribution = " [BEA/BLS via FRED; cached]" if cached else " [BEA/BLS via FRED]"
        irc.reply(" | ".join(output) + attribution)

    econ = wrap(econ, [optional("text")])


Class = Econ
