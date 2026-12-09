"""Bounded live OMDb client. No response cache or request logging."""
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

BASE = "https://www.omdbapi.com/"
IMDB_ID = re.compile(r"tt[0-9]{7,12}\Z", re.I)
MAX_BYTES = 1024 * 1024

class CinemaError(Exception):
    pass

def clean(value):
    if not isinstance(value, (str, int, float)):
        return ""
    s = " ".join("".join(ch if ch in "\t\r\n" else "" if unicodedata.category(ch).startswith("C") else ch for ch in str(value)).split())
    return "" if s.casefold() in ("n/a", "none", "null", "unknown") else s

def imdb_url(value):
    ident = clean(value).lower()
    return f"https://www.imdb.com/title/{ident}/" if IMDB_ID.fullmatch(ident) else ""

def read_key(path):
    try:
        path = Path(path)
        if not path.is_file() or path.stat().st_mode & 0o077:
            raise CinemaError("API key file must be readable by the bot and owner-only (chmod 600).")
        with path.open(encoding="ascii") as f:
            key = f.read(257).strip()
    except (OSError, UnicodeError):
        raise CinemaError("OMDb API key file is missing or unreadable.") from None
    if not re.fullmatch(r"[A-Za-z0-9]{4,128}", key):
        raise CinemaError("OMDb API key file is invalid.")
    return key

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def provider_error(payload):
    # Never relay raw provider errors: these could echo queries/credentials.
    error = clean(payload.get("Error")).casefold()
    if "key" in error or "unauthorized" in error:
        return "OMDb API key is invalid or not activated."
    if "limit" in error or "quota" in error:
        return "OMDb request limit reached. Try again later."
    if "not found" in error or "no results" in error or "incorrect imdb" in error:
        return "No matching title found. Try search, a release year or an IMDb ID."
    if "too many" in error:
        return "Too many matches. Specify a year or refine your search."
    return "OMDb could not complete that lookup."

class Client:
    def __init__(self, key, timeout=10, opener=None):
        self.key = key
        self.timeout = max(2, min(30, int(timeout)))
        self.opener = opener or build_opener(NoRedirect()).open

    def get(self, **params):
        req = Request(BASE + "?" + urlencode(dict(apikey=self.key, r="json", **params)),
                      headers={"Accept": "application/json", "User-Agent": "CinemaDB-Limnoria/1.0"})
        try:
            with self.opener(req, timeout=self.timeout) as response:
                raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise CinemaError("OMDb response exceeded the size limit.")
            payload = json.loads(raw)
        except HTTPError as exc:
            code = exc.code
            exc.close()
            if code in (401, 403):
                raise CinemaError("OMDb rejected the API key or access.") from None
            if code == 429:
                raise CinemaError("OMDb request limit reached. Try again later.") from None
            raise CinemaError(f"OMDb returned HTTP {code}; try again later.") from None
        except (TimeoutError, URLError, OSError):
            raise CinemaError("OMDb unavailable or timed out; try again later.") from None
        except (UnicodeError, ValueError):
            raise CinemaError("OMDb returned an invalid response.") from None
        if not isinstance(payload, dict):
            raise CinemaError("OMDb returned an invalid response.")
        if str(payload.get("Response", "")).lower() != "true":
            raise CinemaError(provider_error(payload))
        return payload

    def lookup(self, title, kind, year=None, *, season=None, episode=None, plot="short"):
        p = {"plot": plot}
        if IMDB_ID.fullmatch(title):
            p["i"] = title.lower()
        else:
            p["t"] = title
        if year is not None:
            p["y"] = year
        if season is not None:
            p["Season"] = season
        if episode is not None:
            p["Episode"] = episode
        if season is None:
            p["type"] = kind
        result = self.get(**p)
        expected = "episode" if episode is not None else kind
        if season is not None and episode is None:
            if not isinstance(result.get("Episodes"), list):
                raise CinemaError("OMDb did not return episode listings for that season.")
        elif clean(result.get("Type")).lower() != expected:
            raise CinemaError(f"Result is not a {expected}. Use the matching movie or TV command.")
        return result

    def search(self, title, kind, year=None, page=1):
        p = {"s": title, "type": kind, "page": page}
        if year is not None:
            p["y"] = year
        payload = self.get(**p)
        if not isinstance(payload.get("Search"), list):
            raise CinemaError("OMDb returned an invalid search response.")
        return payload
