"""Offline scripture database queries and reference parsing."""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
import re
import sqlite3

BOOKS = (
    "Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Ruth|1 Samuel|2 Samuel|"
    "1 Kings|2 Kings|1 Chronicles|2 Chronicles|Ezra|Nehemiah|Esther|Job|Psalms|Proverbs|"
    "Ecclesiastes|Song of Solomon|Isaiah|Jeremiah|Lamentations|Ezekiel|Daniel|Hosea|Joel|"
    "Amos|Obadiah|Jonah|Micah|Nahum|Habakkuk|Zephaniah|Haggai|Zechariah|Malachi|"
    "Matthew|Mark|Luke|John|Acts|Romans|1 Corinthians|2 Corinthians|Galatians|Ephesians|"
    "Philippians|Colossians|1 Thessalonians|2 Thessalonians|1 Timothy|2 Timothy|Titus|"
    "Philemon|Hebrews|James|1 Peter|2 Peter|1 John|2 John|3 John|Jude|Revelation"
).split("|")
ABBREVIATIONS = (
    "gen exod lev num deut josh judg ruth 1sam 2sam 1kgs 2kgs 1chr 2chr ezra neh esth job ps prov "
    "eccl song isa jer lam ezek dan hos joel amos obad jonah mic nah hab zeph hag zech mal "
    "matt mark luke john acts rom 1cor 2cor gal eph phil col 1thess 2thess 1tim 2tim tit phlm heb jas "
    "1pet 2pet 1jn 2jn 3jn jude rev"
).split()
VERSIONS = {
    "KJV": "King James Version (1769 tradition)",
    "WEB": "World English Bible (archived edition)",
    "ASV": "American Standard Version (1901)",
}
def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.casefold())
ALIASES = {}
for i, (book, abbrev) in enumerate(zip(BOOKS, ABBREVIATIONS), 1):
    ALIASES[norm(book)] = i
    ALIASES[abbrev] = i
    if book[0].isdigit():
        num, name = book.split(" ", 1)
        ALIASES[("i", "ii", "iii")[int(num)-1]+norm(name)] = i
        ALIASES[("first", "second", "third")[int(num)-1]+norm(name)] = i
for alias, name in {
    "ge":"Genesis", "gn":"Genesis", "ex":"Exodus", "exo":"Exodus", "lv":"Leviticus",
    "nu":"Numbers","nm":"Numbers","dt":"Deuteronomy","deu":"Deuteronomy",
    "jdg":"Judges","jgs":"Judges","psalm":"Psalms","psa":"Psalms","pss":"Psalms",
    "pr":"Proverbs","prv":"Proverbs","ecc":"Ecclesiastes","songofsongs":"Song of Solomon",
    "sos":"Song of Solomon","canticles":"Song of Solomon","is":"Isaiah","ezk":"Ezekiel",
    "mt":"Matthew","mat":"Matthew","mk":"Mark","mrk":"Mark","lk":"Luke","luk":"Luke",
    "jn":"John","jhn":"John","ac":"Acts","ro":"Romans","1co":"1 Corinthians","2co":"2 Corinthians",
    "1th":"1 Thessalonians","2th":"2 Thessalonians","1ti":"1 Timothy","2ti":"2 Timothy",
    "jam":"James","1pe":"1 Peter","2pe":"2 Peter","1peter":"1 Peter","2peter":"2 Peter",
    "1jhn":"1 John","2jhn":"2 John","3jhn":"3 John","re":"Revelation","revelations":"Revelation",
    "1sa":"1 Samuel","2sa":"2 Samuel","1ki":"1 Kings","2ki":"2 Kings","1ch":"1 Chronicles","2ch":"2 Chronicles",
}.items():
    ALIASES[alias] = BOOKS.index(name)+1

class BibleError(Exception):
    pass

def book_id(name):
    n = ALIASES.get(norm(name))
    if not n:
        raise BibleError("Unknown Bible book. Try Genesis, Psalm, John or 1 Corinthians.")
    return n

def version_code(s):
    code = s.upper()
    if code not in VERSIONS:
        raise BibleError("Supported versions: KJV, WEB, ASV.")
    return code

@dataclass(frozen=True)
class Reference:
    book: int
    chapter: int
    start: int | None = None
    end: int | None = None

    @property
    def name(self):
        return BOOKS[self.book-1]

    def display(self):
        base = f"{self.name} {self.chapter}"
        if self.start is None:
            return base
        return f"{base}:{self.start}" + (f"-{self.end}" if self.end != self.start else "")

def reference(text):
    # Accept numeric book names, colon verse references and hyphen/en dash.
    text = text.strip().replace("–", "-").replace("—", "-")
    if len(text) > 100:
        raise BibleError("Reference is too long.")
    m = re.fullmatch(r"(.+?)\s*(\d{1,3})(?:\s*:\s*(\d{1,3})(?:\s*-\s*(\d{1,3}))?)?", text)
    # The book may end in a digit only in invalid inputs. Resolve book alias.
    if not m:
        raise BibleError("Use a reference such as John 3:16, John 3:16-18 or Psalm 23.")
    b = book_id(m[1].strip())
    c = int(m[2])
    start = int(m[3]) if m[3] else None
    end = int(m[4]) if m[4] else start
    if c < 1 or (start is not None and (start < 1 or end < start)):
        raise BibleError("Chapter and verse numbers must be positive and in order.")
    return Reference(b, c, start, end)

def paged(rows, page, size=3):
    if not rows:
        if page != 1:
            raise BibleError("No results; use page 1.")
        return [], 0, 1
    pages = math.ceil(len(rows)/size)
    if not 1 <= page <= pages:
        raise BibleError(f"Choose page 1-{pages}.")
    return rows[(page-1)*size:page*size], len(rows), pages

class Scripture:
    def __init__(self, path=None):
        self.path = Path(path or Path(__file__).with_name("scripture.sqlite3")).resolve()

    def connect(self):
        if not self.path.is_file():
            raise BibleError("Scripture database missing. Reinstall the complete Bible package.")
        try:
            conn = sqlite3.connect(self.path.as_uri()+"?mode=ro&immutable=1", uri=True, timeout=3)
            conn.execute("PRAGMA query_only=ON")
            return conn
        except sqlite3.Error as exc:
            raise BibleError("Scripture database is unavailable.") from exc

    def query(self, sql, args=()):
        conn = self.connect()
        try:
            return conn.execute(sql, args).fetchall()
        except sqlite3.Error as exc:
            raise BibleError("Scripture database query failed. Verify installation.") from exc
        finally:
            conn.close()

    def counts(self):
        return dict(self.query("SELECT version,count(*) FROM verses GROUP BY version"))

    def passage(self, version, ref):
        version = version_code(version)
        chapter = self.query("SELECT book,chapter,verse,text FROM verses WHERE version=? AND book=? AND chapter=? ORDER BY verse",
                             (version,ref.book,ref.chapter))
        if not chapter:
            raise BibleError(f"{ref.name} chapter {ref.chapter} is unavailable in {version}.")
        if ref.start is None:
            return chapter
        maximum = chapter[-1][2]
        if ref.start > maximum or ref.end > maximum:
            raise BibleError(f"{ref.name} {ref.chapter} has verses through {maximum} in {version}.")
        return [r for r in chapter if ref.start <= r[2] <= ref.end]

    def search(self, version, term, exact_word=False, testament=None):
        version = version_code(version)
        term = " ".join(term.split()).casefold()
        if not 2 <= len(term) <= 100 or not any(c.isalnum() for c in term):
            raise BibleError("Search for a word or phrase of 2-100 characters.")
        sql = "SELECT book,chapter,verse,text FROM verses WHERE version=? AND instr(folded,?)>0"
        args = (version, term)
        if testament == "OT":
            sql += " AND book<=39"
        elif testament == "NT":
            sql += " AND book>=40"
        rows = self.query(sql+" ORDER BY book,chapter,verse", args)
        if exact_word:
            rex = re.compile(r"(?<!\w)"+re.escape(term)+r"(?!\w)", re.IGNORECASE)
            rows = [r for r in rows if rex.search(r[3])]
        return rows

    def random(self, version, testament=None):
        sql = "SELECT book,chapter,verse,text FROM verses WHERE version=? AND text<>''"
        if testament == "OT": sql += " AND book<=39"
        elif testament == "NT": sql += " AND book>=40"
        rows = self.query(sql+" ORDER BY random() LIMIT 1", (version_code(version),))
        if not rows:
            raise BibleError("No verse available.")
        return rows[0]

    def book_stats(self, version, book):
        rows = self.query("SELECT count(DISTINCT chapter),count(*) FROM verses WHERE version=? AND book=?", (version_code(version),book))
        return rows[0]

DAILY = (
    "Genesis 1:1", "Psalm 23:1", "Psalm 27:1", "Psalm 34:8", "Psalm 46:1",
    "Psalm 51:10", "Psalm 90:12", "Psalm 100:5", "Psalm 119:105", "Psalm 121:2",
    "Psalm 139:14", "Proverbs 3:5", "Proverbs 16:9", "Ecclesiastes 3:1", "Isaiah 40:31",
    "Isaiah 41:10", "Micah 6:8", "Matthew 5:9", "Matthew 6:33", "Matthew 11:28",
    "Matthew 22:39", "Luke 6:31", "John 1:5", "John 3:16", "John 8:12",
    "John 14:27", "Romans 5:1", "Romans 8:28", "Romans 12:12", "Romans 15:13",
    "1 Corinthians 13:4", "1 Corinthians 13:13", "2 Corinthians 5:7", "Galatians 5:22",
    "Ephesians 2:8", "Philippians 4:6", "Philippians 4:13", "Colossians 3:15", "1 Thessalonians 5:16",
    "Hebrews 11:1", "James 1:5", "1 Peter 5:7", "1 John 4:8", "Revelation 21:4",
)
def daily_ref(day=None):
    day = day or datetime.now(timezone.utc).date()
    offset = int(hashlib.sha256(str(day).encode()).hexdigest()[:12],16) % len(DAILY)
    return reference(DAILY[offset])

def format_ref(row):
    return f"{BOOKS[row[0]-1]} {row[1]}:{row[2]}"
