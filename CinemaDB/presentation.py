"""Stateless command parsing and bounded IRC result formatting."""
import math
import re
import shlex
from .client import CinemaError, IMDB_ID, clean, imdb_url

YEAR = re.compile(r"(18[7-9][0-9]|19[0-9]{2}|20[0-9]{2})\Z")
MODES = {"summary", "search", "cast", "plot", "ratings", "awards", "boxoffice",
         "imdb", "seasons", "season", "episode", "help", "status"}
MAX_LINE = 350

def clip(text, limit):
    s = clean(text)
    b = s.encode("utf-8")
    if len(b) <= limit:
        return s
    prefix = b[:max(0,limit-3)].decode("utf-8","ignore")
    head, sep, tail = prefix.rpartition(" ")
    if sep and len(head) > len(prefix)*0.7:
        prefix = head
    return prefix.rstrip() + "…"

def number(value, label, upper):
    if not re.fullmatch(r"[1-9][0-9]{0,3}", value) or int(value)>upper:
        raise CinemaError(f"{label} must be 1–{upper}.")
    return int(value)

def parse(query, kind):
    try:
        lexer = shlex.shlex(query or "", posix=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        lexer.quotes = '"'
        tokens = list(lexer)
    except ValueError:
        raise CinemaError("Unmatched quotation mark in title.") from None
    if len(query or "") > 600:
        raise CinemaError("Query is too long.")
    opts = {"notice": False, "page": 1, "year": None}
    words = []
    explicit_page = False
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token == "--notice":
            opts["notice"] = True
        elif token in ("--page", "--year"):
            i += 1
            if i >= len(tokens):
                raise CinemaError(f"{token} requires a value.")
            if token == "--page":
                opts["page"] = number(tokens[i], "Page", 100)
                explicit_page = True
            else:
                if not YEAR.fullmatch(tokens[i]):
                    raise CinemaError("Release year must be a four-digit year (1870–2099).")
                opts["year"] = int(tokens[i])
        elif token.startswith("--"):
            raise CinemaError("Unknown option. Use --year YYYY, --page N or --notice.")
        else:
            words.append(token)
        i += 1
    mode = words[0].lower() if words and words[0].lower() in MODES else ("summary" if words else "help")
    if words and words[0].lower() in MODES:
        words.pop(0)
    if kind == "general" and mode not in ("help", "status"):
        raise CinemaError("Use !movie <title> or !tv <title>. See !cinema help.")
    if mode in ("help", "status"):
        if words or explicit_page or opts["year"] is not None:
            raise CinemaError(f"{mode} takes no title or date options.")
        return mode, "", opts, None, None
    if mode in ("seasons","season","episode") and kind != "series":
        raise CinemaError("Use !tv seasons, !tv season or !tv episode.")
    if mode == "boxoffice" and kind != "movie":
        raise CinemaError("Box office is only available for movies.")
    if explicit_page and mode not in ("search","season"):
        raise CinemaError("--page is supported only with search or season.")
    season = episode = None
    if mode == "episode":
        if len(words)<3:
            raise CinemaError("Usage: !tv episode <series> <season> <episode>.")
        episode = number(words.pop(), "Episode", 9999)
        season = number(words.pop(), "Season", 999)
    elif mode == "season":
        if len(words)<2:
            raise CinemaError("Usage: !tv season <series> <season> [--page N].")
        season = number(words.pop(), "Season", 999)
    if not words:
        raise CinemaError("A title or IMDb ID is required.")
    if mode == "imdb" and (len(words)!=1 or not IMDB_ID.fullmatch(words[0])):
        raise CinemaError("Provide an IMDb title ID, such as tt0816692.")
    fallback = None
    if len(words)>1 and opts["year"] is None and YEAR.fullmatch(words[-1]) and mode != "imdb":
        # Ambiguous trailing years (e.g. Blade Runner 2049): try literal title
        # if the title/year combination has no match. --year resolves ambiguity.
        fallback = " ".join(words)
        opts["year"] = int(words.pop())
    title = " ".join(words).strip()
    if not title or len(title.encode("utf-8"))>250:
        raise CinemaError("Enter a shorter title (up to 250 UTF-8 bytes).")
    opts["fallback"] = fallback
    return mode, title, opts, season, episode

class Format:
    def __init__(self, color=True):
        self.color = color

    def bold(self, s, color="11"):
        text = clean(s)
        return f"\x02\x03{color}{text}\x0f" if self.color else text

    def label(self, name, value, limit=120, color="11"):
        value = clip(value, limit)
        return f"{self.bold(name+':', color)} {value}" if value else ""

    def join(self, *fields):
        return " | ".join(x for x in fields if x)

    def head(self, label, value="", color="11"):
        return self.join(self.bold("CinemaDB"+(" "+label if label else ""), color), value)

    def title(self, row):
        title = clip(row.get("Title"), 94) or "Untitled"
        year = clip(row.get("Year"), 24)
        return self.bold(title+(f" ({year})" if year else ""), "08")

    def rating(self,row):
        result = []
        rating = clean(row.get("imdbRating"))
        if rating:
            result.append(self.label("IMDb", rating+"/10", 28,"08"))
        votes = clean(row.get("imdbVotes"))
        if votes:
            result.append(self.label("Votes",votes,24))
        other = row.get("Ratings")
        if isinstance(other,list):
            seen=set()
            for item in other[:20]:
                if not isinstance(item,dict):
                    continue
                src = clean(item.get("Source")).lower()
                if src in seen:
                    continue
                seen.add(src)
                if src=="rotten tomatoes":
                    result.append(self.label("Rotten Tomatoes",item.get("Value"),24,"04"))
                elif src=="metacritic":
                    result.append(self.label("Metacritic",item.get("Value"),24,"03"))
        if not any("Metacritic" in x for x in result):
            score = clean(row.get("Metascore"))
            if score:
                result.append(self.label("Metacritic",score+"/100",24,"03"))
        return self.join(*result) or "Ratings not reported"

    def source(self, row):
        return self.head("Source",self.join("OMDb (CC BY-NC 4.0)",imdb_url(row.get("imdbID"))))

    def details(self, mode, row, kind):
        title = self.title(row)
        header=self.head("TV" if kind=="series" else "Movie",title)
        credits=self.join(self.label("Director",row.get("Director"),80),
                          self.label("Cast",row.get("Actors"),130))
        if mode=="summary":
            meta=self.join(clip(row.get("Rated"),20),clip(row.get("Runtime"),24),clip(row.get("Genre"),68))
            if clean(row.get("totalSeasons")):
                meta=self.join(meta,self.label("Seasons",row.get("totalSeasons"),12))
            if clean(row.get("Season")) and clean(row.get("Episode")):
                meta=self.join(meta,f"S{clip(row.get('Season'),8)}E{clip(row.get('Episode'),8)}")
            lines=[self.join(header,meta), self.head("Credits",credits) if credits else None,
                   self.head("Ratings",self.rating(row)),
                   self.head("Plot",clip(row.get("Plot"),275) or "Not reported"),
                   self.source(row)]
        elif mode=="cast":
            lines=[header,self.head("Credits",credits or "Cast and director not reported"),
                   self.head("Writers",clip(row.get("Writer"),260) or "Not reported"),self.source(row)]
        elif mode=="plot":
            lines=[header,self.head("Plot",clip(row.get("Plot"),275) or "Not reported"),self.source(row)]
        elif mode=="ratings":
            lines=[header,self.head("Ratings",self.rating(row)),self.source(row)]
        elif mode=="awards":
            lines=[header,self.head("Awards",clip(row.get("Awards"),265) or "Not reported","07"),self.source(row)]
        elif mode=="boxoffice":
            lines=[header,self.head("Box office",clip(row.get("BoxOffice"),95) or "Not reported by OMDb"),self.source(row)]
        elif mode=="seasons":
            lines=[header,self.head("Seasons",clip(row.get("totalSeasons"),20) or "Not reported"),self.source(row)]
        else:
            lines=[header,self.source(row)]
        return [x for x in lines if x]

    def search(self, payload, page, trigger, title):
        rows = [r for r in payload["Search"][:10] if isinstance(r,dict)]
        total_raw=clean(payload.get("totalResults"))
        total=int(total_raw) if total_raw.isdigit() and len(total_raw)<9 else len(rows)
        pages=max(1,min(100,math.ceil(total/10)))
        lines=[self.head("Search",f"{total} matches | Page {page}/{pages} | OMDb")]
        for n in range(0,len(rows),2):
            fields=[]
            for r in rows[n:n+2]:
                ident=clip(r.get("imdbID"),16)
                fields.append(self.title(r)+(f" [{ident}]" if IMDB_ID.fullmatch(ident) else ""))
            lines.append(self.head("Matches"," | ".join(fields)))
        if not rows:
            lines.append(self.head("Matches","No titles reported on this page."))
        # No separate navigation message: preserve a six-line maximum.
        return lines

    def season(self, payload, page):
        rows=[r for r in payload["Episodes"] if isinstance(r,dict)]
        pages=max(1,math.ceil(len(rows)/8))
        if page>pages:
            raise CinemaError(f"Season listing has {pages} page(s).")
        lines=[self.head("Season",self.join(self.bold(clip(payload.get("Title"),90),"08"),
                      "Season "+(clip(payload.get("Season"),10) or "?"),f"Page {page}/{pages} | {len(rows)} episodes | OMDb"))]
        subset=rows[(page-1)*8:page*8]
        for n in range(0,len(subset),2):
            fields=[]
            for r in subset[n:n+2]:
                ident=clip(r.get("imdbID"),16)
                rating=clip(r.get("imdbRating"),10)
                fields.append(f"E{clip(r.get('Episode'),8) or '?'} {self.bold(clip(r.get('Title'),70),'08')}"
                               +(f" ({rating}/10)" if rating else "")+(f" [{ident}]" if IMDB_ID.fullmatch(ident) else ""))
            lines.append(self.head("Episodes"," | ".join(fields)))
        return lines
