"""Convert currencies using the European Central Bank's dated reference rates."""

from datetime import date
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from pathlib import Path
import re
import tempfile
import threading
import time
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from supybot import callbacks, conf, ircutils
from supybot.commands import optional, wrap


FEED = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
CUBE = "{http://www.ecb.int/vocabulary/2002-08-01/eurofxref}Cube"
RESPONSE_LIMIT = 32 * 1024
CACHE_SECONDS = 300
RETRY_SECONDS = 60
DEFAULT_BASE = "USD"
DEFAULT_TARGETS = ("EUR", "CAD", "GBP", "JPY")
CODE = re.compile(r"[A-Z]{3}")
AMOUNT = re.compile(r"(?:(?:[0-9]{1,12}|[0-9]{1,3}(?:,[0-9]{3}){1,3})(?:\.[0-9]{1,6})?|\.[0-9]{1,6})")
USAGE = "Use !fx, !fx USD CAD, !fx 100 USD CAD, or !fx currencies."


def parse_feed(body):
    if len(body) > RESPONSE_LIMIT or b"<!DOCTYPE" in body.upper():
        raise ValueError("Unexpected ECB feed.")
    root = ElementTree.fromstring(body)
    snapshot = root.find(f"{CUBE}/{CUBE}[@time]")
    if snapshot is None:
        raise ValueError("The ECB feed has no dated snapshot.")
    day = date.fromisoformat(snapshot.attrib["time"])
    rates = {"EUR": Decimal(1)}
    for entry in snapshot.findall(CUBE):
        code = entry.attrib.get("currency", "")
        if not CODE.fullmatch(code) or code in rates:
            raise ValueError("Invalid or duplicate currency in ECB feed.")
        value = Decimal(entry.attrib.get("rate", ""))
        if not value.is_finite() or not Decimal("0.000001") <= value <= Decimal("10000000"):
            raise ValueError("Invalid exchange rate in ECB feed.")
        rates[code] = value
    if not {"USD", "EUR"} <= rates.keys():
        raise ValueError("The ECB feed is missing its core currencies.")
    return day, rates


def fetch_feed():
    request = Request(FEED, headers={"Accept": "application/xml", "User-Agent": "SystemHalt-Flux-Exchange/1.0"})
    with urlopen(request, timeout=7) as response:
        return response.read(RESPONSE_LIMIT + 1)


def parse_request(text):
    parts = text.upper().split()
    if len(parts) in (3, 4) and parts[-2] == "TO":
        del parts[-2]
    if len(parts) not in (2, 3) or not all(CODE.fullmatch(code) for code in parts[-2:]):
        raise ValueError(USAGE)
    source, target = parts[-2:]
    if len(parts) == 2:
        return Decimal(1), source, target, False
    if not AMOUNT.fullmatch(parts[0]):
        raise ValueError("Enter a nonnegative decimal amount, such as 100 or 1,000.50.")
    return Decimal(parts[0].replace(",", "")), source, target, True


def format_rate(value):
    # Keep small cross rates readable in decimal notation.
    return f"{value:,.8f}".rstrip("0").rstrip(".")


class Exchange(callbacks.Plugin):
    """Show dated ECB exchange rates and convert between supported currencies."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.Lock()
        self._snapshot = None
        self._refresh_after = 0
        self._stale = False
        self._cache = Path(conf.supybot.directories.data.dirize("Exchange-ecb.xml"))
        try:
            with self._cache.open("rb") as saved:
                self._snapshot = parse_feed(saved.read(RESPONSE_LIMIT + 1))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, InvalidOperation, ElementTree.ParseError):
            self.log.warning("Could not read the saved ECB exchange rates.")

    def _save(self, body):
        with tempfile.NamedTemporaryFile(dir=self._cache.parent, prefix=".exchange-", delete=False) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(body)
                handle.close()
                temporary.replace(self._cache)
            finally:
                temporary.unlink(missing_ok=True)

    def _rates(self):
        with self._lock:
            if time.monotonic() < self._refresh_after:
                return self._snapshot, self._stale
            try:
                body = fetch_feed()
                snapshot = parse_feed(body)
                if self._snapshot and snapshot[0] < self._snapshot[0]:
                    raise ValueError("The ECB returned an older snapshot.")
            except (OSError, HTTPException, ValueError, InvalidOperation, ElementTree.ParseError):
                self.log.warning("Could not refresh ECB exchange rates.")
                self._refresh_after = time.monotonic() + RETRY_SECONDS
                self._stale = True
                return self._snapshot, True
            if snapshot != self._snapshot:
                try:
                    self._save(body)
                except OSError:
                    self.log.warning("Could not save ECB exchange rates.")
            self._snapshot = snapshot
            self._refresh_after = time.monotonic() + CACHE_SECONDS
            self._stale = False
            return snapshot, False

    def fx(self, irc, msg, args, text):
        """[currencies|[amount] <from> <to>]

        Shows common USD exchange rates, lists supported currency codes, or
        converts an amount using the latest published ECB reference rates.
        """
        text = (text or "").strip()
        listing = text.casefold() == "currencies"
        request = None
        if text and not listing:
            try:
                request = parse_request(text)
            except ValueError as error:
                irc.error(str(error))
                return
        snapshot, stale = self._rates()
        if snapshot is None:
            irc.error("ECB exchange rates are temporarily unavailable.")
            return
        day, rates = snapshot
        stamp = f" [ECB {day}{'; cached' if stale else ''}]"
        if listing:
            label = ircutils.bold(ircutils.mircColor("ECB currencies", "teal"))
            irc.reply(f"{label}: {', '.join(sorted(rates))}{stamp}")
            return
        if request is None:
            summary = " | ".join(
                f"{format_rate(rates[code] / rates[DEFAULT_BASE])} {code}"
                for code in DEFAULT_TARGETS if code in rates
            )
            if not summary:
                irc.error("Use !fx currencies to see currently supported currencies.")
                return
            label = ircutils.bold(ircutils.mircColor(f"1 {DEFAULT_BASE}", "teal"))
            irc.reply(f"{label} = {summary}{stamp}")
            return
        amount, source, target, explicit = request
        missing = sorted({source, target}.difference(rates))
        if missing:
            irc.error(f"Unsupported ECB currency: {', '.join(missing)}. Use !fx currencies.")
            return
        rate = rates[target] / rates[source]
        value = amount * rate
        if explicit and (value >= Decimal("0.01") or not value):
            result = f"{value:,.2f}"
        elif value and value < Decimal("0.00000001"):
            result = "<0.00000001"
        else:
            result = format_rate(value)
        conversion = ircutils.bold(ircutils.mircColor(f"{result} {target}", "teal"))
        irc.reply(f"{format_rate(amount)} {source} = {conversion}{stamp}")

    fx = wrap(fx, [optional("text")])


Class = Exchange
