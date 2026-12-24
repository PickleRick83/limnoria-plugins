"""Offline, fictional Santa tracking engine for Flux."""
from datetime import datetime, timedelta
from pathlib import Path
import random
import secrets
import sqlite3
from zoneinfo import ZoneInfo

VERSION = "1.1.0"
TIMEZONE = "America/New_York"
DEPARTURE_HOUR = 22
RETURN_HOUR = 5

# An imaginary westward tour. These are story locations, not live coordinates.
ROUTE = (
    ("Apia", "Samoa"), ("Auckland", "New Zealand"), ("Wellington", "New Zealand"),
    ("Suva", "Fiji"), ("Sydney", "Australia"), ("Brisbane", "Australia"),
    ("Melbourne", "Australia"), ("Hobart", "Australia"), ("Adelaide", "Australia"),
    ("Perth", "Australia"), ("Tokyo", "Japan"), ("Osaka", "Japan"),
    ("Seoul", "South Korea"), ("Taipei", "Taiwan"), ("Hong Kong", "China"),
    ("Manila", "Philippines"), ("Singapore", "Singapore"), ("Kuala Lumpur", "Malaysia"),
    ("Jakarta", "Indonesia"), ("Bangkok", "Thailand"), ("Hanoi", "Vietnam"),
    ("Dhaka", "Bangladesh"), ("Kathmandu", "Nepal"), ("Kolkata", "India"),
    ("Mumbai", "India"), ("Karachi", "Pakistan"), ("Dubai", "United Arab Emirates"),
    ("Muscat", "Oman"), ("Doha", "Qatar"), ("Nairobi", "Kenya"),
    ("Cairo", "Egypt"), ("Athens", "Greece"), ("Istanbul", "Türkiye"),
    ("Helsinki", "Finland"), ("Stockholm", "Sweden"), ("Warsaw", "Poland"),
    ("Berlin", "Germany"), ("Rome", "Italy"), ("Oslo", "Norway"),
    ("Paris", "France"), ("Brussels", "Belgium"), ("Amsterdam", "Netherlands"),
    ("Madrid", "Spain"), ("Lisbon", "Portugal"), ("London", "United Kingdom"),
    ("Dublin", "Ireland"), ("Reykjavik", "Iceland"), ("Dakar", "Senegal"),
    ("Accra", "Ghana"), ("Rio de Janeiro", "Brazil"), ("Buenos Aires", "Argentina"),
    ("Santiago", "Chile"), ("Halifax", "Canada"), ("New York", "United States"),
    ("Boston", "United States"), ("Toronto", "Canada"), ("Washington, DC", "United States"),
    ("Atlanta", "United States"), ("Miami", "United States"), ("Nashville", "United States"),
    ("Chicago", "United States"), ("New Orleans", "United States"),
    ("Mexico City", "Mexico"), ("Dallas", "United States"), ("Denver", "United States"),
    ("Phoenix", "United States"), ("Salt Lake City", "United States"),
    ("Los Angeles", "United States"), ("San Francisco", "United States"),
    ("Seattle", "United States"), ("Vancouver", "Canada"),
    ("Anchorage", "United States"), ("Honolulu", "United States"),
)

PREP = (
    "He's inspecting the sleigh's cookie-powered navigation system.",
    "He's checking the naughty list against the backup naughty list.",
    "He's helping the elves wrap a suspiciously noisy present.",
    "He's trying to convince Rudolph that his nose is not a disco light.",
    "He's topping up the sleigh with premium Christmas magic.",
    "He's untangling approximately six miles of Christmas lights.",
    "He's conducting a quality-control test on a batch of gingerbread.",
    "He's making sure the reindeer know which end of the sleigh is forward.",
    "He's checking the weather with the North Pole's snowman meteorologist.",
    "He's polishing his boots until they reflect the aurora.",
    "He's arguing with the gift-label printer about paper jams.",
    "He's holding a final briefing with the reindeer flight crew.",
    "He's looking for his glasses, which are on his nose.",
    "He's testing the chimney-entry simulator.",
    "He's approving the elves' emergency candy cane inventory.",
    "He's double-checking the sleigh's rooftop landing gear.",
    "He's calibrating Rudolph's nose for low-visibility approaches.",
    "He's trying on three identical red suits to choose the best one.",
    "He's reviewing the worldwide rooftop delivery route.",
    "He's rebooting the North Pole gift server.",
    "He's giving the reindeer a motivational speech about snacks.",
    "He's investigating why all the chocolate coins have disappeared.",
    "He's running a sleigh engine check and shouting ho-ho-hold on!",
    "He's accepting a very official cup of hot cocoa from Mrs. Claus.",
    "He's checking the sleigh's DNS: Definitely Nice Santa.",
    "He's deploying the final Christmas Eve gift-manifest update.",
    "He's explaining to an elf why the sleigh doesn't need a software update midflight.",
    "He's finding room for one more enormous teddy bear.",
    "He's testing the emergency snowball launcher on a snowbank.",
    "He's making sure every stocking has a matching candy cane.",
)
PREP_DETAIL = (
    "The elves are reporting maximum festive readiness.",
    "Rudolph is demanding overtime pay in carrots.",
    "Mrs. Claus has banned further cookie-related testing.",
    "The workshop Wi-Fi password is still HoHoHo.",
    "The toy department has declared a glitter emergency.",
    "The naughty-list database is finally responding.",
    "A snowman has volunteered as ground control.",
    "The cocoa supply is holding steady.",
    "North Pole operations reports 100% Christmas spirit.",
    "An elf has filed a candy cane requisition.",
    "The reindeer are taking their scheduled snack break.",
    "The head elf says everything is totally under control. Probably.",
    "A penguin wearing a headset has shown up for moral support.",
    "The gift bags are now sorted by chimney size.",
    "Someone put tinsel on the network switch again.",
    "The sleigh's dashboard is blinking festive green.",
    "The emergency marshmallow reserve remains classified.",
    "The snow is coming down in extra-festive mode.",
    "A team of elves is on standby with duct tape.",
    "The workshop radio is playing nonstop Christmas cheer.",
)
TRAVEL = (
    "He's climbing down a chimney and hoping nobody lit the fireplace.",
    "He's quietly filling stockings before the family dog notices.",
    "He's extracting his beard from a particularly stubborn chimney.",
    "He's delivering presents with the stealth of a very round ninja.",
    "He's eating a cookie for strictly scientific purposes.",
    "He's landing the sleigh on a roof with questionable parking arrangements.",
    "He's leaving gifts under a tree guarded by a suspicious cat.",
    "He's checking his list on a candy cane-powered tablet.",
    "He's navigating an apartment building with no chimney whatsoever.",
    "He's squeezing through a chimney that definitely looked wider in the brochure.",
    "He's politely negotiating with a gingerbread security guard.",
    "He's trying to stop a reindeer from eating the Christmas wreath.",
    "He's leaving a remote-controlled car and resisting the urge to test-drive it.",
    "He's performing an emergency gift-wrap repair on a rooftop.",
    "He's quietly replacing an empty cookie plate with a thank-you note.",
    "He's taking a brief rooftop break to shake snow from his boots.",
    "He's attempting a silent landing despite eight very chatty reindeer.",
    "He's catching a runaway teddy bear before it slides off the sleigh.",
    "He's delivering an extra-large stocking full of holiday cheer.",
    "He's asking Rudolph for directions after the sleigh GPS said 'recalculating.'",
    "He's giving the local rooftops a quick Christmas-magic inspection.",
    "He's trying to remember where he parked the sleigh.",
    "He's waving to a startled night-shift worker from above the rooftops.",
    "He's dropping off gifts while avoiding squeaky floorboards.",
    "He's making an important tactical withdrawal from a plate of cookies.",
    "He's testing his new chimney exit maneuver. Results are mixed.",
    "He's apologizing to a snowman for borrowing its scarf.",
    "He's checking that no gift accidentally contains a spare reindeer bell.",
    "He's sending the elves a rooftop delivery status report.",
    "He's checking a stocking large enough to qualify as luggage.",
    "He's tiptoeing past a very suspicious hamster.",
    "He's catching a candy cane that fell out of his pocket.",
    "He's brushing soot off his suit and pretending it never happened.",
    "He's sliding down a chimney using the patented Claus maneuver.",
    "He's completing a precision sleigh landing without waking the neighbors.",
    "He's swapping a chewed-up gift ribbon for a fresh one.",
    "He's delivering a mountain of presents with a tiny bit of Christmas magic.",
    "He's giving the sleigh a festive systems check between rooftops.",
    "He's arranging presents with the precision of a data center engineer.",
    "He's trying to convince a doorbell camera he's just a festive delivery driver.",
    "He's recovering his hat from an enthusiastic puppy.",
    "He's carefully delivering a fragile snow globe.",
    "He's attempting to fit one last gift beneath a very crowded tree.",
    "He's following a trail of suspiciously delicious cookie crumbs.",
    "He's whispering 'ho ho ho' at the lowest possible volume.",
    "He's rechecking the next rooftop on his imaginary flight plan.",
)
TRAVEL_DETAIL = (
    "Rudolph is providing emergency runway lighting.",
    "The sleigh is running on cookies and questionable decisions.",
    "The elves back at mission control are cheering.",
    "The chimney department has not returned his calls.",
    "The reindeer have requested another carrot stop.",
    "Christmas spirit levels are off the charts.",
    "The onboard cookie detector is going wild.",
    "The gift manifest has passed its latest sanity check.",
    "His boots are officially 90% soot.",
    "The sleigh's festive navigation system is online.",
    "The nearest cat has been sworn to secrecy.",
    "The emergency candy cane supply is intact.",
    "The elves have logged this as a successful operation.",
    "Mrs. Claus has reminded him to drink some water.",
    "The reindeer are maintaining an impeccable rooftop formation.",
    "No stockings were harmed during this operation.",
    "An elf has labelled this a completely normal Christmas incident.",
    "The sleigh's network link is holding steady.",
    "The snowflake sensor is reporting festive activity.",
    "The gingerbread crew is standing by.",
    "The hot cocoa in his thermos is miraculously still warm.",
    "Ground control has cleared him for the next rooftop.",
    "His hat remains at a very aerodynamic angle.",
    "The reindeer union has approved this maneuver.",
    "The sleigh's bells are operating in stealth mode.",
    "A spare roll of ribbon has saved the day.",
    "He's pleased to report no unscheduled snowbank landings.",
    "A highly classified marshmallow operation is underway.",
    "The cookie quality assurance team approves.",
    "His gift-delivery record remains delightfully chaotic.",
)

def position(now=None):
    """Return (Christmas year, phase, city index). Input must be timezone-aware."""
    tz = ZoneInfo(TIMEZONE)
    if now is None:
        now = datetime.now(tz)
    elif now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    else:
        now = now.astimezone(tz)
    year = now.year if now.month == 12 else now.year - 1
    start = datetime(year, 12, 24, DEPARTURE_HOUR, tzinfo=tz)
    finish = datetime(year, 12, 25, RETURN_HOUR, tzinfo=tz)
    if now < start:
        return year, "prep", -1
    if now >= finish:
        return year, "home", -1
    fraction = (now - start) / (finish - start)
    return year, "travel", min(len(ROUTE) - 1, int(fraction * len(ROUTE)))


def _next_variant(db_path, year, phase, stop, action_count, detail_count):
    """Reserve a unique slot atomically; preserves sequence across reloads/restarts."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(path), timeout=10) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS sequence (
            year INTEGER NOT NULL, phase TEXT NOT NULL, stop INTEGER NOT NULL,
            seed TEXT NOT NULL, counter INTEGER NOT NULL,
            PRIMARY KEY (year, phase, stop))""")
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT seed, counter FROM sequence WHERE year=? AND phase=? AND stop=?",
            (year, phase, stop),
        ).fetchone()
        if row is None:
            seed, count = secrets.token_hex(16), 0
            db.execute("INSERT INTO sequence VALUES (?, ?, ?, ?, ?)",
                       (year, phase, stop, seed, 1))
        else:
            seed, count = row
            db.execute("UPDATE sequence SET counter=? WHERE year=? AND phase=? AND stop=?",
                       (count + 1, year, phase, stop))
        # Keep only recent seasons. Each phase stores just one row.
        db.execute("DELETE FROM sequence WHERE year < ?", (year - 2,))
    # Shuffle each axis and pair them by a rotating offset. Every activity
    # appears once before any activity recurs, and every pair is unique.
    rng = random.Random(seed)
    actions = list(range(action_count))
    details = list(range(detail_count))
    rng.shuffle(actions)
    rng.shuffle(details)
    block, slot = divmod(count % (action_count * detail_count), action_count)
    action = actions[slot]
    detail = details[(block + slot) % detail_count]
    return action, detail, count


def report(db_path, now=None):
    year, phase, stop = position(now)
    if phase == "home":
        return ("[Santa Tracker] North Pole | Santa is safely back home, cozy by the fireplace "
                "with Mrs. Claus, drinking hot chocolate. The reindeer are asleep. Merry Christmas!")
    if phase == "prep":
        heading = "[Santa Tracker] North Pole | PRE-FLIGHT"
        actions, details = PREP, PREP_DETAIL
    else:
        city, country = ROUTE[stop]
        heading = "[Santa Tracker] {}, {} | IN FLIGHT".format(city, country)
        actions, details = TRAVEL, TRAVEL_DETAIL
    size = len(actions) * len(details)
    # One shared shuffled sequence per phase, across every route stop.
    action, detail, count = _next_variant(db_path, year, phase, -1, len(actions), len(details))
    result = "{} | {} {}".format(heading, actions[action], details[detail])
    # More requests than the whole pool for this phase? Still never repeat an exact
    # report: give each subsequent report a unique serial, rather than going silent.
    if count >= size:
        result += " (Update #{})".format(count + 1)
    return result


# Standard mIRC/HexChat formatting controls. Reset every styled span so
# subsequent IRC messages and the readable activity text keep their defaults.
BOLD = "\x02"
COLOR = "\x03"
RESET = "\x0f"
RED = "04"
GREEN = "03"
GOLD = "07"


def _paint(text, color, bold=False):
    return (BOLD if bold else "") + COLOR + color + text + RESET


def festive(message):
    """Color a plain tracker report without changing its visible content."""
    heading, *parts = message.split(" | ", 2)
    label, location = heading.split("] ", 1)
    colored = (
        _paint("[Santa", RED, bold=True)
        + " "
        + _paint("Tracker]", GREEN, bold=True)
        + " "
        + _paint(location, GOLD, bold=True)
    )
    if len(parts) == 2:
        status, activity = parts
        status_color = RED if status == "IN FLIGHT" else GREEN
        return colored + " | " + _paint(status, status_color, bold=True) + " | " + activity + RESET
    return colored + " | " + _paint(parts[0], GREEN) + RESET
