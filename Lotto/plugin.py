"""Fetch the latest published draw for two games from NY Open Data."""

from datetime import datetime
from http.client import HTTPException
import json
from pathlib import Path
import re
import tempfile
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from supybot import callbacks, conf, ircutils
from supybot.commands import optional, wrap


GAMES = {
    "megamillions": ("Mega Millions", "5xaw-6ayf", "Mega Ball"),
    "powerball": ("Powerball", "d6yy-54nr", "Powerball"),
}
ALIASES = {"mega": "megamillions", "mm": "megamillions", "pb": "powerball"}
COLORS = {"megamillions": ("purple", "orange"), "powerball": ("teal", "red")}
QUERY = urlencode({"$order": "draw_date DESC", "$limit": 1})
CACHE_SECONDS = 300
RETRY_SECONDS = 60
RESPONSE_LIMIT = 32 * 1024


def parse_draw(game, row):
    if not isinstance(row, dict):
        raise ValueError("Missing draw record.")
    stamp = row.get("draw_date")
    numbers = row.get("winning_numbers")
    if not isinstance(stamp, str) or not isinstance(numbers, str):
        raise ValueError("Missing draw date or winning numbers.")
    day = datetime.fromisoformat(stamp).date()
    balls = numbers.split()
    if game == "megamillions":
        bonus = row.get("mega_ball")
        if not isinstance(bonus, str):
            raise ValueError("Missing Mega Ball.")
        balls.append(bonus.strip())
    if len(balls) != 6 or any(re.fullmatch(r"[0-9]{1,2}", ball) is None for ball in balls):
        raise ValueError("Expected five white balls and one bonus ball.")
    values = [int(ball) for ball in balls]
    maximum, bonus_maximum = (70, 24) if game == "megamillions" else (69, 26)
    if (
        len(set(values[:5])) != 5
        or not all(1 <= value <= maximum for value in values[:5])
        or not 1 <= values[5] <= bonus_maximum
    ):
        raise ValueError("Invalid draw numbers.")
    return day, values[:5], values[5]


def fetch_draw(game):
    dataset = GAMES[game][1]
    request = Request(
        f"https://data.ny.gov/resource/{dataset}.json?{QUERY}",
        headers={"Accept": "application/json", "User-Agent": "SystemHalt-Flux-Lotto/1.0"},
    )
    with urlopen(request, timeout=6) as response:
        body = response.read(RESPONSE_LIMIT + 1)
    if len(body) > RESPONSE_LIMIT:
        raise ValueError("Draw response was too large.")
    rows = json.loads(body)
    if not isinstance(rows, list) or len(rows) != 1:
        raise ValueError("Expected one latest draw.")
    return rows[0]


class Lotto(callbacks.Plugin):
    """Show the latest published Mega Millions and Powerball winning numbers."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._locks = {game: threading.Lock() for game in GAMES}
        self._last_draw = {}
        self._status = {}
        for game in GAMES:
            try:
                row = json.loads(self._cache_path(game).read_text(encoding="utf-8"))
                self._last_draw[game] = parse_draw(game, row)
            except FileNotFoundError:
                pass
            except (OSError, ValueError):
                self.log.warning("Could not load the saved %s draw.", GAMES[game][0])

    def _cache_path(self, game):
        return Path(conf.supybot.directories.data.dirize(f"Loto-{game}.json"))

    def _save_draw(self, game, row):
        path = self._cache_path(game)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=".lotto-", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            try:
                json.dump(row, handle)
                handle.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)

    def _lookup(self, game):
        with self._locks[game]:
            now = time.monotonic()
            retry_at, stale = self._status.get(game, (0, False))
            if now < retry_at:
                return self._last_draw.get(game), stale
            try:
                row = fetch_draw(game)
                draw = parse_draw(game, row)
                previous = self._last_draw.get(game)
                if previous and draw[0] < previous[0]:
                    raise ValueError("The provider returned an older draw.")
            except (HTTPException, OSError, ValueError):
                self.log.warning("Could not refresh the %s draw from NY Open Data.", GAMES[game][0])
                self._status[game] = (time.monotonic() + RETRY_SECONDS, True)
                return self._last_draw.get(game), True
            if draw != previous:
                try:
                    self._save_draw(game, row)
                except OSError:
                    self.log.warning("Could not save the %s draw.", GAMES[game][0])
            self._last_draw[game] = draw
            self._status[game] = (time.monotonic() + CACHE_SECONDS, False)
            return draw, False

    def lotto(self, irc, msg, args, selection):
        """[mega millions|powerball]

        Shows the latest published draw from NY Open Data. With no game, shows both.
        """
        games = GAMES
        if selection:
            game = "".join(selection.casefold().split()).replace("-", "")
            game = ALIASES.get(game, game)
            if game not in GAMES:
                irc.error("Use !lotto, !lotto mega millions, or !lotto powerball.")
                return
            games = (game,)
        replies = []
        for game in games:
            name, _, bonus_name = GAMES[game]
            game_color, bonus_color = COLORS[game]
            title = ircutils.bold(ircutils.mircColor(name, game_color))
            draw, stale = self._lookup(game)
            if draw is None:
                replies.append(f"{title}: results temporarily unavailable")
                continue
            day, balls, bonus = draw
            numbers = ircutils.bold(" ".join(f"{value:02d}" for value in balls))
            bonus_ball = ircutils.bold(ircutils.mircColor(f"{bonus_name} {bonus:02d}", bonus_color))
            cached = " [cached]" if stale else ""
            replies.append(f"{title} ({day}): {numbers} + {bonus_ball}{cached}")
        irc.replies(replies, joiner=" | ")

    lotto = wrap(lotto, [optional("text")])


Class = Lotto
