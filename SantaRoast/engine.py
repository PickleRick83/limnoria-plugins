"""Persistent roast selection, cooldowns, opt-outs and scoped statistics."""
from contextlib import closing, contextmanager
from pathlib import Path
import random
import re
import sqlite3
import time
from math import ceil

try:
    from . import bank
except ImportError:  # Allow standalone tests without Limnoria.
    import bank

# RFC1459 nickname/channel case folding. Use the IRC client's matching when
# validating current membership; this fold is only for persistent keys.
FOLD = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ[]\\^", "abcdefghijklmnopqrstuvwxyz{}|~")
NICK = re.compile(r"^[A-Za-z_\[\]\\`^{}|][A-Za-z0-9_\[\]\\`^{}|~-]{0,63}$")


def fold(value):
    return value.translate(FOLD)


def parse(text, sender):
    words = text.split()
    if not words:
        return "roast", "general", sender
    first = words[0].lower()
    if first in ("help", "categories", "stats", "top", "optout", "optin", "version"):
        if len(words) != 1:
            raise RoastError("Usage: santaroast " + first)
        return first, None, None
    if first in bank.ALIASES:
        if len(words) > 2:
            raise RoastError("Usage: santaroast [category] [nick]")
        return "roast", first, words[1] if len(words) == 2 else sender
    if len(words) != 1:
        raise RoastError("Unknown category or too many arguments. Use santaroast categories.")
    return "roast", "general", words[0]


class RoastError(Exception):
    pass


class Store:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def transaction(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(str(self.path), timeout=5)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS used (
                    network TEXT NOT NULL, category TEXT NOT NULL, joke TEXT NOT NULL,
                    PRIMARY KEY(network,category,joke));
                CREATE TABLE IF NOT EXISTS cooldowns (
                    network TEXT NOT NULL, role TEXT NOT NULL, nick TEXT NOT NULL,
                    at REAL NOT NULL, PRIMARY KEY(network,role,nick));
                CREATE TABLE IF NOT EXISTS optouts (
                    network TEXT NOT NULL, nick TEXT NOT NULL, PRIMARY KEY(network,nick));
                CREATE TABLE IF NOT EXISTS stats (
                    network TEXT NOT NULL, scope TEXT NOT NULL, nick TEXT NOT NULL,
                    display TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0,
                    received INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(network,scope,nick));
            """)
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    def opt(self, network, nick, out):
        with self.transaction() as db:
            key = (network.casefold(), fold(nick))
            if out:
                db.execute("INSERT OR IGNORE INTO optouts VALUES (?,?)", key)
            else:
                db.execute("DELETE FROM optouts WHERE network=? AND nick=?", key)

    def roast(self, network, scope, sender, target, category="general",
              user_cooldown=15, target_cooldown=45, channel_cooldown=5, now=None):
        if category not in bank.ALIASES:
            raise RoastError("Unknown roast category.")
        if not NICK.fullmatch(sender) or not NICK.fullmatch(target):
            raise RoastError("Invalid IRC nickname.")
        net, scope = network.casefold(), fold(scope)
        src, dst = fold(sender), fold(target)
        now = time.time() if now is None else now
        # Reserve the joke and update counters/cooldowns in one transaction.
        with self.transaction() as db:
            if src != dst and db.execute(
                "SELECT 1 FROM optouts WHERE network=? AND nick=?", (net, dst)
            ).fetchone():
                raise RoastError("That nick has opted out of Santa's roasts.")
            limits = [("sender", src, user_cooldown), ("target", dst, target_cooldown)]
            if scope != "@private":
                limits.append(("channel", scope, channel_cooldown))
            for role, nick, seconds in limits:
                row = db.execute(
                    "SELECT at FROM cooldowns WHERE network=? AND role=? AND nick=?",
                    (net, role, nick),
                ).fetchone()
                if row and seconds > 0 and now - row[0] < seconds:
                    raise RoastError(
                        f"Santa needs a cookie break. Try again in {ceil(seconds - (now - row[0]))} seconds."
                    )
            # A broad alias and its constituent categories use the same history.
            # Reset an individual leaf only after every selected joke is used.
            choices = bank.pool(category)
            used = set(db.execute("SELECT category,joke FROM used WHERE network=?", (net,)))
            available = [j for j in choices if (j[0], j[1]) not in used]
            if not available:
                db.executemany("DELETE FROM used WHERE network=? AND category=?",
                               [(net, leaf) for leaf in bank.ALIASES[category]])
                available = choices
            kind, ident, joke = random.choice(available)
            db.execute("INSERT INTO used VALUES (?,?,?)", (net, kind, ident))
            for role, nick, _ in limits:
                db.execute("""
                    INSERT INTO cooldowns VALUES (?,?,?,?)
                    ON CONFLICT(network,role,nick) DO UPDATE SET at=excluded.at
                """, (net, role, nick, now))
            for nick, display, sent, received in (
                (src, sender, 1, 0), (dst, target, 0, 1)
            ):
                db.execute("""
                    INSERT INTO stats VALUES (?,?,?,?,?,?)
                    ON CONFLICT(network,scope,nick) DO UPDATE SET
                        display=excluded.display, sent=stats.sent+excluded.sent,
                        received=stats.received+excluded.received
                """, (net, scope, nick, display, sent, received))
            # The cooldown table need not grow indefinitely.
            db.execute("DELETE FROM cooldowns WHERE at < ?", (now - 7*86400,))
        return kind, joke

    def stats(self, network, scope, nick):
        with self.transaction() as db:
            total = db.execute(
                "SELECT COALESCE(SUM(sent),0) FROM stats WHERE network=? AND scope=?",
                (network.casefold(), fold(scope)),
            ).fetchone()[0]
            row = db.execute(
                "SELECT sent,received FROM stats WHERE network=? AND scope=? AND nick=?",
                (network.casefold(), fold(scope), fold(nick)),
            ).fetchone()
            sent, received = row or (0, 0)
        return total, sent, received

    def top(self, network, scope, limit=5):
        with self.transaction() as db:
            return db.execute("""
                SELECT display,received FROM stats WHERE network=? AND scope=? AND received>0
                ORDER BY received DESC,nick ASC LIMIT ?
            """, (network.casefold(), fold(scope), limit)).fetchall()


def paint(text, color, bold=False):
    return ("\x02" if bold else "") + "\x03" + color + text + "\x0f"


def format_roast(target, category, joke, colors=True):
    if not colors:
        return f"[SantaRoast] [{category.upper()}] {target}: {joke}"
    return (paint("[Santa", "04", True) + paint("Roast]", "03", True)
            + " " + paint("[" + category.upper() + "]", "03", True)
            + " " + paint(target, "07", True) + ": " + joke + "\x0f")
