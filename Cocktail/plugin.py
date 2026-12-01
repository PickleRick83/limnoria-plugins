"""Look up and format recipes for Flux."""

from collections import OrderedDict
from http.client import HTTPException
import json
from pathlib import Path
import re
import threading
import time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from supybot import callbacks, ircutils
from supybot.commands import optional, wrap


API = "https://www.thecocktaildb.com/api/json/v1"
DRINK_PAGE = "https://www.thecocktaildb.com/drink"
BODY_LIMIT = 512 * 1024
CACHE_LIMIT = 128
CACHE_TTL = 1800
KEY = re.compile(r"[A-Za-z0-9_-]{1,128}")
ID = re.compile(r"[0-9]{1,12}")


def clean(value):
    if not isinstance(value, str):
        return ""
    visible = (
        " " if char.isspace() else char
        for char in value
        if char.isspace() or not unicodedata.category(char).startswith("C")
    )
    return " ".join("".join(visible).split())


def clip(text, max_bytes):
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    prefix = encoded[:max_bytes - 3].decode("utf-8", errors="ignore").rstrip()
    boundary = prefix.rfind(" ")
    if boundary > 0 and boundary >= len(prefix) - 18:
        prefix = prefix[:boundary].rstrip()
    return prefix + "..."


def drink_id(record):
    value = record.get("idDrink")
    return value if isinstance(value, str) and ID.fullmatch(value) else None


def fetch_drinks(key, endpoint, query=None):
    suffix = "?" + urlencode(query) if query else ""
    req = Request(
        f"{API}/{key}/{endpoint}.php{suffix}",
        headers={"Accept": "application/json", "User-Agent": "SystemHalt-Flux-Cocktail/1.0"},
    )
    with urlopen(req, timeout=6) as response:
        body = response.read(BODY_LIMIT + 1)
    if len(body) > BODY_LIMIT:
        raise ValueError("Recipe response too large.")
    payload = json.loads(body)
    if not isinstance(payload, dict) or "drinks" not in payload:
        raise ValueError("Missing recipe response.")
    drinks = payload["drinks"]
    if drinks is None:
        return []
    if not isinstance(drinks, list):
        raise ValueError("Invalid recipe response.")
    return [drink for drink in drinks if isinstance(drink, dict) and drink_id(drink)]


def recipe_reply(drink):
    name = clip(clean(drink.get("strDrink")), 35)
    if not name:
        raise ValueError("Missing drink name.")
    title = ircutils.bold(ircutils.mircColor(name, "teal"))
    glass = clip(clean(drink.get("strGlass")), 23)
    if glass:
        title += f" ({glass})"
    ingredients = []
    for number in range(1, 16):
        ingredient = clean(drink.get(f"strIngredient{number}"))
        if ingredient:
            measure = clean(drink.get(f"strMeasure{number}"))
            ingredients.append(f"{measure} {ingredient}" if measure else ingredient)
    instructions = clean(drink.get("strInstructions"))
    lines = [title]
    if ingredients:
        lines.append("Ingredients: " + clip(", ".join(ingredients), 120))
    if instructions:
        lines.append("Method: " + clip(instructions, 105))
    lines.append(f"TheCocktailDB: {DRINK_PAGE}/{drink_id(drink)}")
    return " | ".join(lines)


class Cocktail(callbacks.Plugin):
    """Find recipes by name or get a random drink from TheCocktailDB."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._cache = OrderedDict()
        self._lock = threading.Lock()

    def _key(self):
        path = self.registryValue("keyFile")
        if not path:
            return "1"
        with Path(path).open(encoding="utf-8") as handle:
            key = handle.read(1024).strip()
        if not KEY.fullmatch(key):
            raise ValueError("Invalid TheCocktailDB key file.")
        return key

    def _search(self, query):
        key = self._key()
        random = not query or query.casefold() == "random"
        name = query.casefold()
        if not random:
            with self._lock:
                cached = self._cache.get(name)
                if cached and time.monotonic() < cached[0]:
                    self._cache.move_to_end(name)
                    return cached[1]
        drinks = fetch_drinks(key, "random") if random else fetch_drinks(key, "search", {"s": query})
        choices = {clean(drink.get("strDrink")).casefold(): drink for drink in drinks if clean(drink.get("strDrink"))}
        selected = choices.get(name)
        if selected is None and choices and (random or len(choices) == 1):
            selected = next(iter(choices.values()))
        if selected:
            identifier = drink_id(selected)
            results = fetch_drinks(key, "lookup", {"i": identifier})
            recipe = next((drink for drink in results if drink_id(drink) == identifier), None)
            if recipe is None:
                raise ValueError("Recipe details were not available.")
            reply = recipe_reply(recipe)
        elif choices:
            names = [clip(clean(drink["strDrink"]), 48) for drink in list(choices.values())[:5]]
            reply = "Matches (try one by name): " + ", ".join(names)
        else:
            reply = "No matching drink. Try !cocktail margarita or !cocktail random."
        if not random:
            ttl = CACHE_TTL if choices else 60
            with self._lock:
                self._cache[name] = (time.monotonic() + ttl, reply)
                self._cache.move_to_end(name)
                if len(self._cache) > CACHE_LIMIT:
                    self._cache.popitem(last=False)
        return reply

    def cocktail(self, irc, msg, args, text):
        """[drink name|random]

        Find a cocktail recipe by name or show a random drink.
        """
        query = clean(text)
        if len(query) > 80:
            irc.error("Use a drink name of 80 characters or fewer.")
            return
        try:
            reply = self._search(query)
        except HTTPError as error:
            error.close()
            if error.code in (401, 403):
                irc.error("TheCocktailDB denied access. Check the API key.")
            elif error.code == 429:
                irc.error("TheCocktailDB is rate-limiting requests. Try again in a minute.")
            else:
                irc.error("TheCocktailDB is temporarily unavailable.")
            return
        except (OSError, ValueError, HTTPException):
            self.log.warning("Could not fetch a recipe from TheCocktailDB.")
            irc.error("Couldn't look up that recipe from TheCocktailDB.")
            return
        irc.reply(reply)

    cocktail = wrap(cocktail, [optional("text")])


Class = Cocktail
