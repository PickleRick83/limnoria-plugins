"""Bounded HTTP lookups and complaint dataset parsing."""

import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from threading import Lock
from time import monotonic
from urllib.error import HTTPError
from urllib.request import Request, urlopen


SITE = "https://oilandmiles.com"
API = SITE + "/api/v1"
DATA_PAGE = SITE + "/data"
NHTSA_API = "https://api.nhtsa.gov/recalls/recallsByVehicle"
NHTSA_LOOKUP = "https://www.nhtsa.gov/recalls"
COMPLAINT_CSV = SITE + "/assets/data/nhtsa-complaints-by-model-2010-2025.csv"
TOPCODES_JSON = SITE + "/assets/data/code-complaints.json"
COMPLAINT_EDITIONS = {
    "6a938d5e04bae0ac5c464e9b41c02dda2e8b0e2faed19ec853967ee932702177": "2026-08-25",
}


class MissingRecord(ValueError):
    """The provider reports that the requested record is missing."""


def compact(text):
    return "".join(character for character in text.casefold() if character.isalnum())


def complaints_csv(body):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig"), newline=""))
    required = {"make", "model", "model_year", "component", "complaints", "year_total"}
    if not required.issubset(reader.fieldnames or ()):
        raise ValueError("Unexpected complaint dataset columns")
    vehicles = {}
    for row in reader:
        key = int(row["model_year"]), compact(row["make"] + row["model"])
        # Keep the original make/model pair so similarly spelled vehicles remain distinct.
        name = f'{row["make"]} {row["model"]}'
        matches = vehicles.setdefault(key, {})
        total, components = matches.setdefault(name, (int(row["year_total"]), []))
        if total != int(row["year_total"]):
            raise ValueError("Inconsistent complaint totals")
        components.append((int(row["complaints"]), row["component"]))
    if not vehicles:
        raise ValueError("Empty complaint dataset")
    edition = COMPLAINT_EDITIONS.get(sha256(body).hexdigest())
    date = f"snapshot {edition}" if edition else f"downloaded {datetime.now(timezone.utc):%Y-%m-%d}"
    return vehicles, date


class DataClient:
    def __init__(self):
        self._cache = {}
        self._cache_lock = Lock()
        self._complaints_lock = Lock()

    def _fetch(self, url, parser, ttl, limit, accept, timeout=7):
        with self._cache_lock:
            cached = self._cache.get(url)
            if cached and cached[0] > monotonic():
                return cached[1]

        request = Request(url, headers={
            "Accept": accept,
            "User-Agent": "Limnoria-OilAndMiles/0.1",
        })
        try:
            with urlopen(request, timeout=timeout) as response:
                body = response.read(limit + 1)
        except HTTPError as error:
            if error.code == 404:
                error.close()
                raise MissingRecord from error
            error.close()
            raise
        if len(body) > limit:
            raise ValueError("Provider response exceeded the size limit")
        result = parser(body)
        with self._cache_lock:
            if len(self._cache) >= 128:
                del self._cache[min(self._cache, key=lambda key: self._cache[key][0])]
            self._cache[url] = monotonic() + ttl, result
        return result

    def oil(self, path, expected):
        def parse(body):
            value = json.loads(body)["data"]
            if not isinstance(value, expected):
                raise ValueError("Unexpected Oil & Miles response")
            return value

        return self._fetch(API + path, parse, 3600, 1024**2, "application/json")

    def recalls(self, query):
        def parse(body):
            payload = json.loads(body)
            rows = payload["results"]
            if not isinstance(rows, list) or payload["Count"] != len(rows):
                raise ValueError("Unexpected NHTSA response")
            return rows

        return self._fetch(
            NHTSA_API + "?" + query, parse, 1800, 2 * 1024**2, "application/json"
        )

    def topcodes(self):
        return self._fetch(TOPCODES_JSON, json.loads, 3600, 1024**2, "application/json")

    def complaints(self):
        with self._complaints_lock:
            return self._fetch(
                COMPLAINT_CSV, complaints_csv, 86400, 12 * 1024**2, "text/csv", timeout=15
            )
