"""Google Safe Browsing v5 lookup and bounded in-memory verdict cache."""

from collections import OrderedDict
from enum import Enum
import json
from pathlib import Path
import re
from threading import Lock
from time import monotonic
from urllib.parse import urldefrag, urlsplit

import requests


ENDPOINT = "https://safebrowsing.googleapis.com/v5/urls:search"
MAX_RESPONSE = 65536
KEY_RE = re.compile(r"[A-Za-z0-9_-]{20,128}")
DURATION_RE = re.compile(r"[0-9]{1,12}(?:\.[0-9]{1,9})?s")


class Verdict(Enum):
    CLEAR = "clear"
    FLAGGED = "flagged"
    UNAVAILABLE = "unavailable"


class PreviewStopped(Exception):
    def __init__(self, verdict):
        super().__init__(verdict.value)
        self.verdict = verdict


def _key_from_file(path):
    if not path or not Path(path).is_absolute():
        raise ValueError("Expected an absolute Safe Browsing key file path")
    with Path(path).open("r", encoding="ascii") as handle:
        key = handle.read(512).strip()
    if not KEY_RE.fullmatch(key):
        raise ValueError("Invalid Safe Browsing key file")
    return key


def _request(url, key):
    with requests.get(
        ENDPOINT,
        params={"urls": url},
        headers={"X-Goog-Api-Key": key, "Accept": "application/json"},
        timeout=(2, 3),
        allow_redirects=False,
        stream=True,
    ) as response:
        if response.status_code != 200:
            raise ValueError(f"Safe Browsing HTTP status {response.status_code}")
        body = bytearray()
        deadline = monotonic() + 4
        for chunk in response.iter_content(chunk_size=8192):
            body.extend(chunk)
            if len(body) > MAX_RESPONSE or monotonic() > deadline:
                raise ValueError("Safe Browsing response exceeded limits")
    payload = json.loads(body)
    if not isinstance(payload, dict):
        raise ValueError("Invalid Safe Browsing response")
    threats = payload.get("threats", [])
    duration = payload.get("cacheDuration", "")
    if not isinstance(threats, list) or not isinstance(duration, str) or not DURATION_RE.fullmatch(duration):
        raise ValueError("Invalid Safe Browsing verdict")
    verdict = Verdict.FLAGGED if threats else Verdict.CLEAR
    limit = 1800 if threats else 86400
    return verdict, min(float(duration[:-1]), limit)


class SafeBrowsing:
    def __init__(self, logger):
        self._logger = logger
        self._cache = OrderedDict()
        self._retry_after = 0
        self._lock = Lock()

    def check(self, raw_url, key_file):
        try:
            url = urldefrag(raw_url)[0]
            parsed = urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None:
                return Verdict.UNAVAILABLE
            key = _key_from_file(key_file)
        except (OSError, ValueError):
            return Verdict.UNAVAILABLE

        with self._lock:
            now = monotonic()
            cached = self._cache.get(url)
            if cached and cached[0] > now:
                self._cache.move_to_end(url)
                return cached[1]
            if self._retry_after > now:
                return Verdict.UNAVAILABLE

        try:
            verdict, duration = _request(url, key)
        except (requests.RequestException, OSError, ValueError):
            with self._lock:
                now = monotonic()
                if self._retry_after <= now:
                    self._logger.warning("Google Safe Browsing lookup unavailable.")
                    self._retry_after = now + 15
            return Verdict.UNAVAILABLE

        with self._lock:
            self._cache[url] = (monotonic() + duration, verdict)
            self._cache.move_to_end(url)
            if len(self._cache) > 1024:
                self._cache.popitem(last=False)
        return verdict
