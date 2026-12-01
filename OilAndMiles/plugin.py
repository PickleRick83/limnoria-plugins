"""Expose Oil & Miles and NHTSA lookups through the IRC car command."""

from datetime import datetime
from http.client import HTTPException
import re
from urllib.parse import quote, urlencode, urlsplit

from supybot import callbacks, ircutils
from supybot.commands import optional, wrap

from . import data


HELP = "code, coolant, cost, coverage, jobs, complaints, recalls, codes, compare, topcodes, tools"
TOOLS = {
    "light": ("Dashboard symbols", "/dashboard-symbols"),
    "symptom": ("Symptom finder", "/symptoms"),
    "oil": ("Oil change interval calculator", "/calculators/oil-change-due"),
    "estimate": ("Local repair estimate", "/calculators/car-repair-estimate"),
    "belt": ("Timing belt due calculator", "/calculators/timing-belt-due"),
    "vin": ("VIN decoder (enter your VIN on the site)", "/decoders/vin-decoder"),
    "glossary": ("Car repair glossary", "/glossary"),
}
MAKES_WITH_SPACES = (
    "alfa romeo", "aston martin", "land rover", "mercedes benz", "rolls royce",
)
MODEL_ALIASES = {
    ("honda", "crv"): "CR-V", ("honda", "hrv"): "HR-V",
    ("honda", "crz"): "CR-Z", ("mazda", "cx5"): "CX-5",
    ("mazda", "cx50"): "CX-50", ("mazda", "cx30"): "CX-30",
    ("toyota", "rav4"): "RAV4", ("ford", "f150"): "F-150",
}
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
VEHICLE = re.compile(r"([0-9]{4}) ([A-Za-z0-9][A-Za-z0-9 .&+/'-]{1,95})")
CODE = re.compile(r"[PBCU][0-9A-F]{4}")
REPLY_BYTES = 340


class Usage(ValueError):
    """A short message for invalid command arguments or an ambiguous match."""


def clean(value):
    return " ".join(CONTROL.sub(" ", str(value)).split())


def shorten(value, limit):
    encoded = value.encode("utf-8")
    if len(encoded) <= limit:
        return value
    if limit < 4:
        return ""
    return encoded[:limit - 3].decode("utf-8", errors="ignore").rstrip() + "..."


def styled(text, color):
    return ircutils.bold(ircutils.mircColor(text, color))


def make_reply(title, detail, credit="", url="", color="teal"):
    head = styled(shorten(clean(title), 64), color)
    tail = " | " + " ".join(part for part in (credit, url) if part) if credit or url else ""
    budget = REPLY_BYTES - len((head + " | " + tail).encode("utf-8"))
    body = shorten(clean(detail), budget)
    return head + (" | " + body if body else "") + tail


def source_url(url):
    if not isinstance(url, str) or len(url) > 190 or clean(url) != url or " " in url:
        raise ValueError("Invalid Oil & Miles source URL")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "oilandmiles.com" or not parsed.path.startswith("/"):
        raise ValueError("Unexpected Oil & Miles source URL")
    return url


def parse_vehicle(text):
    match = VEHICLE.fullmatch(text)
    if not match or not 1886 <= int(match[1]) <= 2100:
        raise Usage("Enter a year, make and model, e.g. 2017 Honda CR-V.")
    year, name = match.groups()
    if "/" in name:
        parts = [part.strip() for part in name.split("/")]
    else:
        make = next((m for m in MAKES_WITH_SPACES if name.casefold().startswith(m + " ")), None)
        parts = [name[:len(make)], name[len(make):].strip()] if make else name.split(" ", 1)
    if len(parts) != 2 or not all(data.compact(part) for part in parts):
        raise Usage("Enter year, make and model. For a multiword make, use YEAR MAKE / MODEL.")
    return int(year), parts[0], parts[1]


def canonical_model(make, model):
    key = data.compact(make)
    for (alias_make, alias_model), spelling in MODEL_ALIASES.items():
        if key == alias_make and data.compact(model) == alias_model:
            return spelling
        first, _, rest = model.partition(" ")
        if key == alias_make and rest and data.compact(first) == alias_model:
            return f"{spelling} {rest}"
    return model


def indexed_vehicle(text):
    text, marker, selection = text.partition(" #")
    if marker and (not re.fullmatch(r"[0-9]{1,3}", selection) or int(selection) < 1):
        raise Usage("Add a result number at the end, e.g. #2.")
    return parse_vehicle(text), int(selection) if marker else 1


def price_range(bounds, currency):
    low, high = bounds["low"], bounds["high"]
    if type(low) is not int or type(high) is not int or not 0 <= low <= high:
        raise ValueError("Invalid repair price")
    symbol = "$" if currency == "USD" else ""
    return f"{symbol}{low:,}–{symbol}{high:,}"


def priced_vehicle(rows, text):
    year, make, model = parse_vehicle(text)
    base = f"{year} {make} {model}"
    key = data.compact(base)
    exact = [row for row in rows if data.compact(row["vehicle"]) == key]
    if len(exact) == 1:
        return exact[0]

    # Match whole words in a longer listing, accounting for punctuation such as CR-V.
    matches = []
    for row in rows:
        words = row["vehicle"].split()
        for end in range(3, len(words)):
            if data.compact(" ".join(words[:end])) == key:
                if words[end].casefold() not in {"hybrid", "phev", "electric", "plug-in", "ev"}:
                    matches.append(row)
                break
    if len(matches) == 1:
        return matches[0]
    if matches or exact:
        options = " / ".join(row["vehicle"] for row in (exact + matches)[:3])
        raise Usage("Specify the engine or trim: " + options)
    raise Usage(f"No vehicle-specific price in Oil & Miles for {base}.")


def coverage_term(row):
    term = row.get("term") or {}
    limits = []
    if term.get("years"):
        limits.append(f'{term["years"]} years')
    if term.get("miles"):
        limits.append(f'{term["miles"]:,} miles')
    text = " / ".join(limits)
    if text and term.get("from"):
        text += f' from {term["from"]}'
    dates = [f"{label} {row[key]}" for key, label in (("start", "started"), ("end", "ends"))
             if row.get(key)]
    return ", ".join(part for part in [text, *dates] if part)


class OilAndMiles(callbacks.Plugin):
    """Look up automotive data and tools in IRC."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self.data = data.DataClient()

    def _mirrored(self, irc, msg):
        if not msg.channel or msg.channel.casefold() not in {
            channel.casefold() for channel in self.registryValue("relayChannels")
        }:
            return False
        network, nick = irc.network.casefold(), msg.nick.casefold()
        dalnet = {name.casefold() for name in self.registryValue("dalnetNetworks")}
        systemhalt = {name.casefold() for name in self.registryValue("systemhaltNetworks")}
        relay_nick = self.registryValue("dalnetRelayNick").casefold()
        suffix = self.registryValue("systemhaltRelaySuffix").casefold()
        return (network in dalnet and nick == relay_nick) or (
            network in systemhalt and bool(suffix) and nick.endswith(suffix)
        )

    def _oil_reply(self, title, detail, url):
        return make_reply(title, detail, "Data: Oil & Miles, CC BY 4.0", source_url(url))

    def _code(self, query):
        code = query.upper()
        if not CODE.fullmatch(code):
            raise Usage("Use !car code P0420.")
        row = self.data.oil(f"/codes/{code}.json", dict)
        return self._oil_reply(code, f'{row["official_name"]}. {row["what_it_does_not_prove"]}', row["url"])

    def _coolant(self, query):
        year, make, model = parse_vehicle(query)
        matches = [row for row in self.data.oil("/coolant.json", list)
                   if row["year"] == year and data.compact(row["make"]) == data.compact(make)
                   and data.compact(row["model"]) == data.compact(model)]
        if not matches:
            raise data.MissingRecord
        if len(matches) != 1:
            raise Usage("Multiple coolant records match. Use the exact model name.")
        match = matches[0]
        path = "/coolant/{}/{}/{}.json".format(
            quote(match["make"], safe=""), quote(match["model"], safe=""), year
        )
        rows = self.data.oil(path, list)
        if not rows:
            raise data.MissingRecord
        specs = " / ".join(dict.fromkeys(f'{row["coolant"]} ({row["source"]})' for row in rows))
        return self._oil_reply(f"{year} {make} {model} coolant", specs, rows[0]["url"])

    def _catalog(self, kind, query):
        field, label = ("code", "meaning") if kind == "codes" else ("job", "label")
        rows = self.data.oil(f"/{kind}.json", list)
        needle = data.compact(query)
        matches = []
        for row in rows:
            searchable = f"{row[field]} {row[label]}"
            if kind == "codes" and row[field] in {"P0420", "P0430"}:
                searchable += " catalytic converter catalyst"
            if needle in data.compact(searchable):
                matches.append(row[field])
        if not matches:
            raise Usage(f"No matches. Try !car {kind} to browse.")
        shown = ", ".join(matches[:8])
        if len(matches) > 8:
            shown += f" (+{len(matches) - 8} more)"
        return self._oil_reply(
            "Trouble codes" if kind == "codes" else "Repair jobs", shown,
            data.API + f"/{kind}.json"
        )

    def _cost_record(self, job):
        jobs = self.data.oil("/costs.json", list)
        key = data.compact(job)
        exact = [row for row in jobs if key in {data.compact(row["job"]), data.compact(row["label"])}]
        if not exact:
            exact = [row for row in jobs if key in data.compact(row["label"])]
        if len(exact) != 1:
            raise Usage("Choose a repair job from !car jobs, e.g. timing-belt.")
        slug = exact[0]["job"]
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            raise ValueError("Unexpected repair job")
        return self.data.oil(f"/costs/{slug}.json", dict)

    def _cost(self, query, compare=False):
        parts = re.split(r" (?=[0-9]{4} )", query, maxsplit=1)
        if not parts[0] or (compare and len(parts) < 2):
            raise Usage("Use !car cost timing-belt [YEAR MAKE MODEL] or !car compare JOB CAR / CAR.")
        record = self._cost_record(parts[0])
        currency = record["currency"]
        market = "U.S. " if currency == "USD" else f"{currency} "
        category = "parts & labor" if "parts and labor" in record.get("note", "").casefold() else "est."
        if len(parts) == 1:
            price = price_range(record["headline"], currency)
            return self._oil_reply(record["label"], f"{market}range across listed cars ({category}) {price}", record["url"])

        vehicles = re.split(r" / (?=[0-9]{4} )", parts[1])
        if len(vehicles) != (2 if compare else 1):
            raise Usage("Use !car compare timing-belt 2019 Honda Odyssey / 2019 Honda Pilot.")
        results = []
        for vehicle in vehicles:
            row = priced_vehicle(record["cars"], vehicle)
            shop = price_range(row["independent_shop"], currency)
            dealer = price_range(row["dealer"], currency)
            results.append(f'{row["vehicle"]}: shop {shop}, dealer {dealer}')
        return self._oil_reply(record["label"], f"{market}{category} | " + " / ".join(results), record["url"])

    def _coverage(self, query):
        (year, make, model), selection = indexed_vehicle(query)
        model = canonical_model(make, model)
        path = "/coverage/{}/{}/{}.json".format(
            quote(make.lower(), safe=""), quote(model.lower(), safe=""), year
        )
        rows = self.data.oil(path, list)
        if not rows:
            raise data.MissingRecord
        if selection > len(rows):
            raise Usage(f"Choose a coverage result from #1 to #{len(rows)}.")
        row = rows[selection - 1]
        title = f"{year} {make} {model} coverage {selection}/{len(rows)}"
        engines = []
        for car in row["cars"]:
            if (data.compact(car["model"]) != data.compact(model)
                    or not car["years"]["from"] <= year <= car["years"]["to"]):
                continue
            engine = car.get("engine") or {}
            if engine.get("displacement"):
                turbo = " turbo" if engine.get("turbo") else ""
                engines.append(f'{engine["displacement"]:g}L{turbo}')
        problem = row.get("problem")
        name = row.get("name") or problem or "Listed coverage program"
        if problem and problem != name:
            name += f" ({problem})"
        detail = " | ".join(filter(None, [name, ", ".join(dict.fromkeys(engines)),
                                           coverage_term(row), "Confirm eligibility by VIN"]))
        return self._oil_reply(title, detail, row["url"])

    def _complaints(self, query):
        year, make, model = parse_vehicle(query)
        index, date = self.data.complaints()
        rows = index.get((year, data.compact(make + model)), {})
        if not rows:
            raise Usage("No match in the Oil & Miles 2010–2025 complaint dataset.")
        if len(rows) != 1:
            raise Usage("Multiple vehicles match in the complaint dataset. Check the model spelling.")
        name, (total, components) = next(iter(rows.items()))
        top = ", ".join(f"{shorten(component, 37)} {count:,}" for count, component in sorted(components, reverse=True)[:3])
        return self._oil_reply(f"{year} {name} complaints", f"{total:,} owner reports ({date}) | {top}", data.DATA_PAGE)

    def _topcodes(self, query):
        if query:
            raise Usage("Use !car topcodes.")
        payload = self.data.topcodes()
        ranked = sorted(
            ((entry["complaints"], code) for code, entry in payload["codes"].items()),
            key=lambda item: (-item[0], item[1])
        )
        if not ranked:
            raise data.MissingRecord
        codes = ", ".join(f"{code} {count:,}" for count, code in ranked[:5])
        detail = f'{codes} | complaints snapshot {payload["read"]}, model years {payload["years"]}'
        return self._oil_reply("Most reported codes", detail, data.DATA_PAGE)

    def _recalls(self, query):
        (year, make, model), selection = indexed_vehicle(query)
        model = canonical_model(make, model)
        rows = self.data.recalls(urlencode({"make": make, "model": model, "modelYear": year}))
        title = f"{year} {make} {model} recalls"
        if not rows:
            detail = "No campaigns returned for this model query. Check your VIN privately."
            return make_reply(title, detail, "Source: NHTSA", data.NHTSA_LOOKUP)
        rows = sorted(rows, key=lambda row: datetime.strptime(row["ReportReceivedDate"], "%d/%m/%Y"),
                      reverse=True)
        if " #" in query:
            if selection > len(rows):
                raise Usage(f"Choose a recall result from #1 to #{len(rows)}.")
            row = rows[selection - 1]
            campaign = row["NHTSACampaignNumber"]
            title = f"{title} {selection}/{len(rows)}"
            detail = f'{campaign} {row["Component"].split(":")[0]} | {row["Summary"]}'
        else:
            campaigns = ", ".join(f'#{i} {row["NHTSACampaignNumber"]} {row["Component"].split(":")[0]}'
                                  for i, row in enumerate(rows[:3], 1))
            detail = f"{len(rows)} U.S. campaigns | {campaigns} | Check VIN privately"
        return make_reply(title, detail, "Source: NHTSA", data.NHTSA_LOOKUP)

    def _run(self, command, query):
        if command in {"help", ""}:
            return make_reply("!car", HELP + " | Example: !car code P0420")
        if command == "tools":
            return make_reply("!car tools", ", ".join(TOOLS), "Oil & Miles", data.SITE + "/free-tools")
        if command in TOOLS:
            title, path = TOOLS[command]
            return make_reply(title, "Open the Oil & Miles tool", "", data.SITE + path)
        if command in {"jobs", "codes"}:
            return self._catalog("costs" if command == "jobs" else command, query)
        if command in {"cost", "compare"}:
            return self._cost(query, compare=command == "compare")
        handlers = {
            "code": self._code, "coolant": self._coolant, "coverage": self._coverage,
            "complaints": self._complaints, "topcodes": self._topcodes, "recalls": self._recalls,
        }
        if command not in handlers:
            raise Usage("Unknown lookup. Use !car help.")
        return handlers[command](query)

    def car(self, irc, msg, args, text):
        """[lookup] [arguments]

        Look up codes, coolant, repair costs, warranty programs, complaints and recalls.
        Use !car help or !car tools to see the options.
        """
        if self._mirrored(irc, msg):
            return
        command, _, query = clean(text or "").partition(" ")
        command = command.casefold()
        try:
            result = self._run(command, query)
        except Usage as error:
            result = make_reply("Car lookup", str(error), color="orange")
        except data.MissingRecord:
            if command == "recalls":
                result = make_reply("Car lookup", "No matching NHTSA record.", "Check VIN privately",
                                    data.NHTSA_LOOKUP, color="orange")
            else:
                result = make_reply("Car lookup", "No matching record in Oil & Miles.", color="orange")
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as error:
            self.log.warning("Car lookup (%s) failed: %s", command, type(error).__name__)
            result = make_reply("Car lookup", "Source temporarily unavailable. Try again later.", color="red")
        irc.reply(result, prefixNick=False)

    car = wrap(car, [optional("text")])


Class = OilAndMiles
