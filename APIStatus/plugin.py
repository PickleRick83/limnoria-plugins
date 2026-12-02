"""Report independent API availability and latency from APIzone."""

from datetime import datetime, timezone
from http.client import HTTPException
import json
import re
import threading
import time
from urllib.request import Request, urlopen

from supybot import callbacks, ircutils
from supybot.commands import optional, wrap


SITE = "https://apizone.io/"
STATUS_API = SITE + "api/v1/status"
CACHE_SECONDS = 60
MAX_RESPONSE = 512 * 1024
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
STATUSES = {
    "operational": ("Operational", "green"),
    "degraded": ("Degraded", "orange"),
    "down": ("Down", "red"),
    "unknown": ("Unknown", "dark gray"),
}

FEATURED = (
    "open-meteo", "openweathermap", "weatherapi", "tomorrow-io", "nasa",
    "google-maps", "mapbox", "ipinfo", "nominatim", "ipapi",
    "github", "gitlab", "bitbucket", "docker-hub", "npm", "pypi", "cloudflare",
    "aws-s3", "vercel", "supabase",
    "openai", "anthropic", "google-gemini", "openrouter", "deepseek",
    "hugging-face", "groq", "mistral", "perplexity", "xai",
    "fred", "alpha-vantage", "coinbase", "coingecko", "binance", "kraken",
    "stripe", "paypal", "exchangerate-api", "twelve-data",
    "discord", "slack", "telegram", "twilio", "sendgrid", "mailgun", "resend",
    "youtube", "reddit", "spotify",
)

LIST_HEADING = ircutils.bold("API Status") + " | "
LIST_FIRST = LIST_HEADING + ", ".join(FEATURED[:25]) + " | 1 of 2 — type !more"
LIST_LAST = LIST_HEADING + ", ".join(FEATURED[25:]) + " | full catalog @ " + SITE


def _mirrored(irc, msg):
    if not msg.channel or not ircutils.strEqual(msg.channel, "#engineering"):
        return False
    network, nick = irc.network.casefold(), msg.nick.casefold()
    return (network == "dalnet" and nick == "sh-link") or (
        network in {"system", "systemhalt"} and nick.endswith("|dalnet")
    )


def _clean(text):
    if not isinstance(text, str):
        return ""
    return " ".join(CONTROLS.sub(" ", ircutils.stripFormatting(text)).split())


def _name_key(value):
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def _checked(stamp):
    if not isinstance(stamp, str):
        return ""
    try:
        checked = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if checked.tzinfo is None:
            return ""
        elapsed = max(0, int((datetime.now(timezone.utc) - checked).total_seconds()))
    except (ValueError, OverflowError):
        return ""
    if elapsed < 60:
        return "Checked just now"
    if elapsed < 3600:
        return f"Checked {elapsed // 60} min ago"
    if elapsed < 86400:
        return f"Checked {elapsed // 3600} hr ago"
    return f"Checked {elapsed // 86400} days ago"


def _fetch_catalog():
    request = Request(STATUS_API, headers={
        "Accept": "application/json",
        "User-Agent": "Limnoria-APIStatus/1.0",
    })
    with urlopen(request, timeout=7) as response:
        body = response.read(MAX_RESPONSE + 1)
    if len(body) > MAX_RESPONSE:
        raise ValueError("APIzone response exceeded the size limit.")
    payload = json.loads(body)
    if not isinstance(payload, dict) or not isinstance(payload.get("services"), list):
        raise ValueError("Unexpected APIzone status response.")
    catalog = {}
    for row in payload["services"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid APIzone service entry.")
        slug = row.get("slug")
        if not isinstance(slug, str) or not SLUG.fullmatch(slug) or slug in catalog:
            raise ValueError("Invalid APIzone service slug.")
        catalog[slug] = row
    if not catalog:
        raise ValueError("The APIzone catalog was empty.")
    return catalog


def _format_status(row):
    slug = row["slug"]
    title = _clean(row.get("name")) or slug
    title = title.encode("utf-8")[:72].decode("utf-8", errors="ignore")
    status = row.get("status")
    if not isinstance(status, str) or status not in STATUSES:
        status = "unknown"
    label, color = STATUSES[status]
    tag = ircutils.bold(ircutils.mircColor(f"[{label}]", color))
    pieces = [ircutils.bold(title), tag]
    latency = row.get("lastLatencyMs")
    if status in {"operational", "degraded"} and type(latency) is int and 0 <= latency <= 10**6:
        pieces.append(f"{latency:,} ms")
    checked = _checked(row.get("lastCheckAt"))
    if checked:
        pieces.append(checked)
    if status == "down":
        pieces.append(f"{SITE}status/{slug}")
    return " | ".join(pieces)


class APIStatus(callbacks.Plugin):
    """Look up APIzone status or browse 50 featured services."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._catalog = None
        self._retry_at = 0
        self._cache_lock = threading.Lock()

    def inFilter(self, irc, msg):
        if msg.command == "PRIVMSG" and _mirrored(irc, msg):
            if callbacks.addressed(irc, msg).strip().casefold() == "more":
                return None
        return msg

    def _get_catalog(self):
        with self._cache_lock:
            if time.monotonic() >= self._retry_at:
                try:
                    self._catalog = _fetch_catalog()
                except (OSError, HTTPException, ValueError) as error:
                    self._catalog = None
                    self.log.warning("APIzone lookup failed: %s", type(error).__name__)
                self._retry_at = time.monotonic() + CACHE_SECONDS
            return self._catalog

    def _list(self, irc, msg):
        if irc.finalEvaled:
            # Limnoria's Misc.more pops these IRC messages from its continuation stack.
            second = callbacks._makeReply(
                irc.replyIrc, msg, LIST_LAST, prefixNick=False,
                private=irc.private, notice=irc.notice, to=irc.to,
            )
            private = not irc.replyIrc.isChannel(second.args[0])
            pending = [second]
            if "!" in msg.prefix and "@" in msg.prefix:
                irc._mores[msg.prefix.split("!", 1)[1]] = pending
            irc._mores[msg.nick] = (private, pending)
        irc.reply(LIST_FIRST, prefixNick=False, noLengthCheck=True)

    def apistatus(self, irc, msg, args, query):
        """<service|list>

        Check a service's current status on APIzone. Use list, then more,
        to see 50 featured services.
        """
        if _mirrored(irc, msg):
            irc.noReply()
            return

        query = (query or "").strip().casefold()
        if query == "list":
            self._list(irc, msg)
            return
        if not query:
            irc.reply("Use !apistatus <service> or !apistatus list.", prefixNick=False)
            return

        catalog = self._get_catalog()
        if catalog is None:
            irc.reply("APIzone status is temporarily unavailable.", prefixNick=False)
            return
        row = catalog.get(query)
        if row is None:
            key = _name_key(query)
            matches = [
                candidate for slug, candidate in catalog.items()
                if key and key in {_name_key(slug), _name_key(_clean(candidate.get("name")))}
            ]
            if len(matches) != 1:
                message = ("Several services match. Use the exact service name from !apistatus list."
                           if matches else "APIzone doesn’t monitor that service. Try !apistatus list.")
                irc.reply(message, prefixNick=False)
                return
            row = matches[0]
        irc.reply(_format_status(row), prefixNick=False)

    apistatus = wrap(apistatus, [optional("text")])


Class = APIStatus
