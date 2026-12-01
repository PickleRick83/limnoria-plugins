"""Look up domain records using IANA's RDAP bootstrap and registry servers."""

from collections import OrderedDict
from datetime import datetime
from http.client import HTTPException
import json
import re
from threading import Lock
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from supybot import callbacks, ircutils
from supybot.commands import optional, wrap


BOOTSTRAP = "https://data.iana.org/rdap/dns.json"
# The .co registry serves RDAP but is absent from the IANA DNS bootstrap.
REGISTRY_FALLBACKS = {"co": "https://rdap.registry.co/co/"}
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
RESPONSE_LIMIT = 1024 * 1024
CACHE_LIMIT = 256
DOMAIN_TTL = 600
BOOTSTRAP_TTL = 86400
USAGE = "Use !dwhois example.com with a domain name."


def normalize_domain(text):
    name = unicodedata.normalize("NFC", text.strip().removesuffix(".")).lower()
    try:
        domain = name.encode("idna").decode("ascii")
        if not name.isascii() and domain.encode("ascii").decode("idna").lower() != name:
            raise ValueError("Use the domain's exact ASCII/Punycode spelling.")
    except UnicodeError:
        raise ValueError(USAGE) from None
    labels = domain.split(".")
    if (
        len(domain) > 253 or len(labels) < 2 or labels[-1].isdigit()
        or not all(LABEL.fullmatch(label) for label in labels)
    ):
        raise ValueError(USAGE)
    return domain


def https_host(url):
    address = urlsplit(url)
    if (
        address.scheme != "https" or not address.hostname
        or address.username is not None or address.password is not None
        or address.port not in (None, 443)
        or not all(LABEL.fullmatch(label) for label in address.hostname.split("."))
        or "." not in address.hostname or address.hostname.rsplit(".", 1)[-1].isdigit()
    ):
        raise ValueError("Invalid RDAP service URL.")
    return address.hostname


class RegistryRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            same_host = https_host(req.full_url) == https_host(newurl)
        except ValueError:
            same_host = False
        if not same_host:
            raise URLError("RDAP redirect points outside its registry.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_json(url):
    https_host(url)
    request = Request(
        url,
        headers={"Accept": "application/rdap+json, application/json", "User-Agent": "SystemHalt-Flux-DomainWhois/1.0.1"},
    )
    with build_opener(RegistryRedirect()).open(request, timeout=6) as response:
        body = response.read(RESPONSE_LIMIT + 1)
    if len(body) > RESPONSE_LIMIT:
        raise ValueError("RDAP response was too large.")
    result = json.loads(body)
    if not isinstance(result, dict):
        raise ValueError("Expected an RDAP object.")
    return result


def service_directory(document):
    directory = {}
    services = document.get("services")
    if not isinstance(services, list):
        raise ValueError("IANA's RDAP directory has no services.")
    for row in services:
        if not isinstance(row, list) or len(row) != 2:
            continue
        suffixes, urls = row
        if not isinstance(suffixes, list) or not isinstance(urls, list):
            continue
        for url in urls:
            if not isinstance(url, str):
                continue
            try:
                https_host(url)
            except ValueError:
                continue
            if urlsplit(url).query or urlsplit(url).fragment:
                continue
            for suffix in suffixes:
                if isinstance(suffix, str) and suffix and all(
                    LABEL.fullmatch(label) for label in suffix.lower().split(".")
                ):
                    directory.setdefault(suffix.lower(), url.rstrip("/") + "/")
            break
    if not directory:
        raise ValueError("IANA's RDAP directory had no HTTPS services.")
    return directory


def list_field(record, name):
    result = record.get(name)
    return result if isinstance(result, list) else []


def clean_text(value, limit=55):
    if not isinstance(value, str):
        return ""
    value = "".join(char for char in value if not unicodedata.category(char).startswith("C"))
    value = " ".join(value.split())
    if len(value.encode("utf-8")) <= limit:
        return value
    return value.encode("utf-8")[:limit - 3].decode("utf-8", errors="ignore").rstrip() + "..."


def registrar_name(record):
    for entity in list_field(record, "entities"):
        if not isinstance(entity, dict) or "registrar" not in list_field(entity, "roles"):
            continue
        card = list_field(entity, "vcardArray")
        if len(card) == 2 and isinstance(card[1], list):
            for item in card[1]:
                if isinstance(item, list) and len(item) >= 4 and item[0] == "fn":
                    name = clean_text(item[3])
                    if name:
                        return name
        for identifier in list_field(entity, "publicIds"):
            if isinstance(identifier, dict) and identifier.get("type") == "IANA Registrar ID":
                value = clean_text(identifier.get("identifier"), 20)
                if value.isdigit():
                    return f"IANA ID {value}"
    return ""


def registration_summary(domain, record):
    name = record.get("ldhName") or record.get("unicodeName")
    if record.get("objectClassName") != "domain" or not isinstance(name, str):
        raise ValueError("The registry did not return a domain record.")
    if normalize_domain(name) != domain:
        raise ValueError("The registry returned a different domain.")
    fields = [ircutils.bold(ircutils.mircColor(domain, "teal"))]
    registrar = registrar_name(record)
    if registrar:
        fields.append(f"Registrar: {registrar}")
    dates = {}
    for event in list_field(record, "events"):
        if not isinstance(event, dict) or event.get("eventAction") not in ("registration", "expiration"):
            continue
        try:
            day = datetime.fromisoformat(event.get("eventDate", "")).date()
        except (TypeError, ValueError):
            continue
        dates.setdefault(event["eventAction"], day)
    for action, label in (("registration", "Registered"), ("expiration", "Expires")):
        if action in dates:
            fields.append(f"{label}: {dates[action]}")
    servers = []
    for server in list_field(record, "nameservers"):
        if isinstance(server, dict):
            name = clean_text(server.get("ldhName"), 35).lower()
            if name and name not in servers:
                servers.append(name)
    if servers:
        extra = f" (+{len(servers) - 2})" if len(servers) > 2 else ""
        fields.append("NS: " + ", ".join(servers[:2]) + extra)
    statuses = [clean_text(status, 28) for status in list_field(record, "status")]
    statuses = [status for status in statuses if status]
    if statuses:
        fields.append(f"Status: {', '.join(statuses[:2])}")
    if len(fields) == 1:
        fields.append("Registration record found.")
    return " | ".join(fields)


class DomainWhois(callbacks.Plugin):
    """Show public RDAP registration details for domains."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._directory = {}
        self._directory_lock = Lock()
        self._directory_refresh = 0
        self._cache = OrderedDict()
        self._cache_lock = Lock()

    def _service(self, domain):
        with self._directory_lock:
            if time.monotonic() >= self._directory_refresh:
                try:
                    self._directory = service_directory(fetch_json(BOOTSTRAP))
                except (OSError, HTTPException, ValueError):
                    self._directory_refresh = time.monotonic() + 60
                    self.log.warning("Could not refresh IANA's RDAP directory.")
                else:
                    self._directory_refresh = time.monotonic() + BOOTSTRAP_TTL
            labels = domain.split(".")
            for offset in range(1, len(labels)):
                suffix = ".".join(labels[offset:])
                service = self._directory.get(suffix) or REGISTRY_FALLBACKS.get(suffix)
                if service:
                    return service
            if not self._directory:
                raise URLError("IANA RDAP directory unavailable.")
            return None

    def _lookup(self, domain):
        with self._cache_lock:
            cached = self._cache.get(domain)
            if cached and time.monotonic() < cached[0]:
                self._cache.move_to_end(domain)
                return cached[1]
        service = self._service(domain)
        if service is None:
            return f"No HTTPS RDAP service is listed for .{domain.rsplit('.', 1)[-1]}."
        try:
            summary = registration_summary(domain, fetch_json(f"{service}domain/{domain}"))
        except HTTPError as error:
            if error.code != 404:
                raise
            summary = f"No RDAP record found for {domain}. This doesn't confirm availability."
            ttl = 60
        else:
            ttl = DOMAIN_TTL
        with self._cache_lock:
            self._cache[domain] = (time.monotonic() + ttl, summary)
            self._cache.move_to_end(domain)
            if len(self._cache) > CACHE_LIMIT:
                self._cache.popitem(last=False)
        return summary

    def dwhois(self, irc, msg, args, text):
        """<domain>

        Shows public domain registration details from the registry's RDAP service.
        """
        try:
            domain = normalize_domain(text or "")
        except ValueError as error:
            irc.error(str(error))
            return
        try:
            summary = self._lookup(domain)
        except HTTPError as error:
            if error.code == 429:
                irc.error("The registry is rate-limiting lookups. Try again in a minute.")
            else:
                irc.error(f"The RDAP registry returned HTTP {error.code}.")
            return
        except (OSError, HTTPException, ValueError):
            self.log.warning("Could not retrieve an RDAP record for %s.", domain)
            irc.error("The registry lookup is temporarily unavailable.")
            return
        irc.reply(summary)

    dwhois = wrap(dwhois, [optional("text")])


Class = DomainWhois
