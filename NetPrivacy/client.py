"""A bounded client for public IP metadata. No email addresses are submitted."""
import ipaddress
import json
import threading
import time
import unicodedata
from collections import OrderedDict
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

API = "https://hackmyip.com/api/lookup"
SELF_CHECK = "https://hackmyip.com/breach"
# Full geographic display only for well-known public DNS infrastructure.
PUBLIC_RESOLVERS = frozenset(("8.8.8.8", "8.8.4.4", "1.1.1.1", "1.0.0.1", "9.9.9.9", "149.112.112.112", "2001:4860:4860::8888", "2001:4860:4860::8844", "2606:4700:4700::1111", "2606:4700:4700::1001", "2620:fe::fe", "2620:fe::9"))

class LookupError(Exception):
    pass

def address(value):
    try:
        ip = ipaddress.ip_address(value)
        if "%" in value or not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise ValueError
        if getattr(ip, "ipv4_mapped", None):
            return address(str(ip.ipv4_mapped))
        return str(ip)
    except (TypeError, ValueError):
        raise LookupError("Enter a valid public IPv4 or IPv6 address.") from None

def protected(path):
    """Fail closed when server protection configuration is absent or invalid."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        values = {address(line.split("#", 1)[0].strip()) for line in lines
                  if line.split("#", 1)[0].strip()}
        if not values:
            raise ValueError
        return values
    except (OSError, LookupError, ValueError):
        raise LookupError("IP lookup unavailable: server protection is not configured.") from None

def safe(value, limit=90):
    if value is None or isinstance(value, (dict, list, bool)):
        return "Unavailable"
    value = "".join(c for c in str(value) if not unicodedata.category(c).startswith("C"))
    value = " ".join(value.split())
    # Avoid IRC formatting injection and excessively long responses.
    return value.encode("utf-8")[:limit].decode("utf-8", errors="ignore") or "Unavailable"

def field_map(data, key):
    result = data.get(key)
    return result if isinstance(result, dict) else {}

def parse_result(data, target):
    if not isinstance(data, dict) or data.get("success") is not True:
        raise LookupError("Provider could not complete the lookup.")
    row = data.get("data")
    if not isinstance(row, dict):
        raise LookupError("Invalid provider response.")
    try:
        match = address(row.get("ip")) == target
    except LookupError:
        match = False
    if not match:
        raise LookupError("Provider response did not match the requested address.")
    loc, net, flags = (field_map(row, k) for k in ("location", "network", "privacy"))
    # Keep only necessary display fields, never raw upstream JSON.
    result = {"ip": target,
              "location": {k: safe(loc.get(k)) for k in ("country_name", "country", "region")},
              "network": {k: safe(net.get(k)) for k in ("asn", "isp", "org")},
              "privacy": {k: flags.get(k) if isinstance(flags.get(k), bool) else None for k in ("hosting", "proxy", "mobile")}}
    if target in PUBLIC_RESOLVERS:
        result["location"].update({k: safe(loc.get(k)) for k in ("city", "postal_code", "latitude", "longitude", "timezone")})
    return result

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class Client:
    def __init__(self, ttl=300, clock=time.monotonic, fetch=None):
        self.ttl = max(0, min(3600, ttl))
        self.clock = clock
        self.fetch = fetch or self._fetch
        self.lock = threading.Lock()
        self.cache = OrderedDict()
        self.last = float("-inf")

    def _fetch(self, target):
        request = Request(API + "?" + urlencode({"ip": target}),
                          headers={"Accept": "application/json", "User-Agent": "Limnoria-NetPrivacy/1.0.0"})
        try:
            with build_opener(NoRedirect()).open(request, timeout=8) as response:
                body = response.read(65537)
            if len(body) > 65536:
                raise LookupError("Provider response exceeded size limit.")
            return json.loads(body)
        except HTTPError as exc:
            if exc.code == 429:
                raise LookupError("API rate limit reached; try again later.") from None
            raise LookupError("API returned HTTP %d; try again later." % exc.code) from None
        except (URLError, OSError, ValueError):
            raise LookupError("API unavailable; try again later.") from None

    def lookup(self, value, deny, fresh=False):
        target = address(value)
        if target in deny:
            raise LookupError("Lookup unavailable for this address.")
        if not self.lock.acquire(blocking=False):
            raise LookupError("Another lookup is in progress; try again shortly.")
        try:
            now = self.clock()
            cached = self.cache.get(target)
            if not fresh and cached and now - cached[0] < self.ttl:
                self.cache.move_to_end(target)
                return cached[1]
            # One outstanding request; don't queue a backlog or retry automatically.
            if now - self.last < 3:
                raise LookupError("Please wait a few seconds between uncached lookups.")
            self.last = now
            item = parse_result(self.fetch(target), target)
            self.cache[target] = (self.clock(), item)
            while len(self.cache) > 128:
                self.cache.popitem(last=False)
            return item
        finally:
            self.lock.release()

def relayed(channel, network, nick, relay_channel, relay_network, relay_nick, peer_network, suffix):
    if not channel or channel.casefold() != relay_channel.casefold():
        return False
    n, who = network.casefold(), nick.casefold()
    return ((n == relay_network.casefold() and who == relay_nick.casefold())
            or (bool(suffix) and n == peer_network.casefold() and who.endswith(suffix.casefold())))
