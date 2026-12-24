"""Standalone tests: python3 SantaTracker/test_tracker.py"""
import concurrent.futures
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import re
import unittest
from zoneinfo import ZoneInfo
import tracker

TZ = ZoneInfo("America/New_York")
PREP = datetime(2026, 12, 24, 21, 59, 59, tzinfo=TZ)
START = datetime(2026, 12, 24, 22, tzinfo=TZ)
END = datetime(2026, 12, 25, 5, tzinfo=TZ)


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "SantaTracker.sqlite3"

    def test_timing(self):
        self.assertEqual(tracker.position(PREP), (2026, "prep", -1))
        self.assertEqual(tracker.position(START), (2026, "travel", 0))
        self.assertEqual(tracker.position(END - timedelta(seconds=1)),
                         (2026, "travel", len(tracker.ROUTE) - 1))
        self.assertEqual(tracker.position(END), (2026, "home", -1))
        self.assertEqual(tracker.position(datetime(2027, 1, 1, tzinfo=TZ)),
                         (2026, "home", -1))
        self.assertEqual(tracker.position(datetime(2027, 12, 1, tzinfo=TZ)),
                         (2027, "prep", -1))
        self.assertEqual(tracker.position(START.astimezone(timezone.utc)),
                         (2026, "travel", 0))

    def test_route_all_stops(self):
        self.assertEqual(len(set(tracker.ROUTE)), len(tracker.ROUTE))
        for i, (city, country) in enumerate(tracker.ROUTE):
            moment = START + (END - START) * ((i + .5) / len(tracker.ROUTE))
            self.assertEqual(tracker.position(moment), (2026, "travel", i))
            self.assertIn(city + ", " + country, tracker.report(self.db, moment))

    def test_travel_variants_across_cities(self):
        bodies = []
        for i in range(len(tracker.ROUTE)):
            moment = START + (END - START) * ((i + .5) / len(tracker.ROUTE))
            for _ in range(4):
                body = tracker.report(self.db, moment).split(" | ", 2)[2]
                bodies.append(body)
        self.assertEqual(len(set(bodies)), len(bodies))

    def test_prep_no_repeat(self):
        n = len(tracker.PREP) * len(tracker.PREP_DETAIL) + 25
        reports = [tracker.report(self.db, PREP) for _ in range(n)]
        self.assertEqual(len(set(reports)), n)
        first_actions = [next(a for a in tracker.PREP if a in r)
                         for r in reports[:len(tracker.PREP)]]
        self.assertEqual(len(set(first_actions)), len(tracker.PREP))

    def test_travel_no_repeat(self):
        n = len(tracker.TRAVEL) * len(tracker.TRAVEL_DETAIL) + 25
        reports = [tracker.report(self.db, START) for _ in range(n)]
        self.assertEqual(len(set(reports)), n)
        self.assertIn("Update #", reports[-1])

    def test_concurrent(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            reports = list(pool.map(lambda _: tracker.report(self.db, START), range(100)))
        self.assertEqual(len(set(reports)), 100)

    def test_home(self):
        first = tracker.report(self.db, END)
        self.assertIn("hot chocolate", first)
        self.assertEqual(first, tracker.report(self.db, END + timedelta(days=1)))

    def test_festive_colors(self):
        for moment in (PREP, START, END):
            plain = tracker.report(self.db, moment)
            colored = tracker.festive(plain)
            self.assertIn("\x0304", colored)
            self.assertIn("\x0303", colored)
            self.assertIn("\x0307", colored)
            self.assertTrue(colored.endswith("\x0f"))
            self.assertEqual(re.sub(r"\x03[0-9]{2}|[\x02\x0f]", "", colored), plain)
            self.assertLess(len(colored.encode()), 350)

    def test_irc_length(self):
        heading = max(len(("[Santa Tracker] {}, {} | IN FLIGHT | ").format(*x).encode())
                      for x in tracker.ROUTE)
        for actions, details in ((tracker.PREP, tracker.PREP_DETAIL),
                                 (tracker.TRAVEL, tracker.TRAVEL_DETAIL)):
            self.assertLess(heading + max(len(a.encode()) for a in actions) +
                            max(len(d.encode()) for d in details) + 40, 350)


if __name__ == "__main__":
    unittest.main(verbosity=2)
