"""Display a random English insult from Evil Insult Generator."""

from html import unescape
from http.client import HTTPException
import json
import random
import unicodedata
from urllib.request import Request, urlopen
from uuid import uuid4

from supybot import callbacks, ircutils
from supybot.commands import wrap


ENDPOINT = "https://evilinsult.com/generate_insult.php?lang=en&type=json"
RESPONSE_LIMIT = 16 * 1024
MESSAGE_LIMIT = 300
FALLBACK = (
    "You have the tactical instincts of a moth in a lamp store.",
    "You bring the same energy as a software update at 99 percent.",
    "Somewhere, a village is enjoying the peace and quiet.",
    "Your train of thought has been replaced by a bus service.",
    "If confidence were competence, this would be going much better.",
    "You could lose an argument with a loading screen.",
)


def fetch_insult():
    # The API can serve a cached response for repeated requests to the same URL.
    request = Request(
        f"{ENDPOINT}&_={uuid4().hex}",
        headers={"Accept": "application/json", "User-Agent": "SystemHalt-Flux-Evil/1.0.2"},
    )
    with urlopen(request, timeout=5) as response:
        body = response.read(RESPONSE_LIMIT + 1)
    if len(body) > RESPONSE_LIMIT:
        raise ValueError("Insult response was too large.")
    payload = json.loads(body)
    insult = payload.get("insult") if isinstance(payload, dict) else None
    if not isinstance(insult, str):
        raise ValueError("No insult in the response.")
    safe = (
        " " if char.isspace() else char
        for char in unescape(insult) if char.isspace() or not unicodedata.category(char).startswith("C")
    )
    line = " ".join("".join(safe).split())
    if not line:
        raise ValueError("Empty insult.")
    encoded = line.encode("utf-8")
    if len(encoded) > MESSAGE_LIMIT:
        line = encoded[:MESSAGE_LIMIT - 3].decode("utf-8", errors="ignore").rstrip() + "..."
    return line


class Evil(callbacks.Plugin):
    """Serve a random roast from Evil Insult Generator."""

    threaded = True

    def evil(self, irc, msg, args):
        """Show a random roast."""
        try:
            line = fetch_insult()
        except (OSError, HTTPException, ValueError):
            line = random.choice(FALLBACK)
        label = ircutils.bold(ircutils.mircColor("Evil", "purple"))
        irc.reply(f"{label}: {line}", prefixNick=False)

    evil = wrap(evil, [])


Class = Evil
