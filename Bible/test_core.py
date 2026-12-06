"""Database, parsing, pagination and persistent schedule tests."""
import tempfile
import unittest
from datetime import date,datetime,timezone
from pathlib import Path
from .core import Scripture, reference, BibleError, book_id, paged, daily_ref, DAILY, VERSIONS, BOOKS
from .daily import DailyStore
from .history import CATALOG, find_entry, book_note, HISTORICAL_SOURCES
from .plugin import split_bytes, _parse_options

class BibleCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db=Scripture()

    def test_source_counts(self):
        self.assertEqual(self.db.counts(),{"KJV":31103,"WEB":31102,"ASV":31103})
        self.assertEqual(self.db.query("PRAGMA integrity_check"),[("ok",)])
        self.assertEqual(len(BOOKS),66)
        for v in VERSIONS:
            self.assertEqual(self.db.query("SELECT count(DISTINCT book) FROM verses WHERE version=?",(v,)),[(66,)])

    def test_references(self):
        for value,b,c,start,end in (
            ("John 3:16",43,3,16,16),("1 Cor 13:4–7",46,13,4,7),("Psalm 119:105",19,119,105,105),
            ("II Timothy 3:16",55,3,16,16),("Song of Songs 2:1",22,2,1,1),("Jn3:16",43,3,16,16),
            ("Genesis 1",1,1,None,None),("3 John 1:15",64,1,15,15),
        ):
            r=reference(value)
            self.assertEqual((r.book,r.chapter,r.start,r.end),(b,c,start,end))

    def test_invalid_reference(self):
        for value in ("John 0:1","John 3:0","John 3:18-16","Nope 1:1","John","John 3:1-4:2"):
            with self.assertRaises(BibleError):
                reference(value)
        for value in ("John 99:1","John 3:999","Psalm 23:8"):
            with self.assertRaises(BibleError):
                self.db.passage("KJV",reference(value))

    def test_real_text(self):
        for v in VERSIONS:
            row=self.db.passage(v,reference("John 3:16"))[0]
            self.assertIn("God so loved the world",row[3])
            self.assertEqual(row[:3],(43,3,16))
        self.assertEqual(len(self.db.passage("KJV",reference("Psalm 23"))),6)
        self.assertEqual(len(self.db.passage("WEB",reference("John 3:16-18"))),3)
        # A verse number present only as an editorial annotation is intentionally blank.
        self.assertEqual(self.db.passage("WEB",reference("Acts 8:37"))[0][3],"")

    def test_search_literal_and_concordance(self):
        phrase=self.db.search("KJV","love",False,"NT")
        exact=self.db.search("KJV","love",True,"NT")
        self.assertGreater(len(phrase),len(exact))
        self.assertTrue(all(r[0]>=40 for r in exact))
        self.assertEqual(self.db.search("KJV","xxyyzz"),[])
        with self.assertRaises(BibleError): self.db.search("KJV","%")
        self.assertEqual(self.db.search("KJV","' OR 1=1 --"),[])

    def test_daily_and_random(self):
        self.assertEqual(daily_ref(date(2026,12,6)),daily_ref(date(2026,12,6)))
        for v in VERSIONS:
            for ref in DAILY:
                self.assertTrue(self.db.passage(v,reference(ref))[0][3])
            self.assertLessEqual(self.db.random(v,"OT")[0],39)
            self.assertGreaterEqual(self.db.random(v,"NT")[0],40)

    def test_catalog(self):
        self.assertEqual(book_note("rom")[0],"Romans")
        self.assertEqual(len(find_entry("person","Joseph")),2)
        self.assertTrue(find_entry("place","Jerusalem"))
        self.assertTrue(find_entry("event","Babylonian exile"))
        self.assertTrue(find_entry("dictionary","grace"))
        for row in CATALOG["event"]:
            self.assertTrue(not row[5] or row[5] in HISTORICAL_SOURCES)

    def test_paging(self):
        self.assertEqual(paged(list(range(8)),2,3),([3,4,5],8,3))
        self.assertEqual(paged([],1),([],0,1))
        with self.assertRaises(BibleError): paged([1],0)

    def test_options(self):
        self.assertEqual(_parse_options("search love --notice --page 2 --version WEB --nt"),(["search","love"],True,2,"NT","WEB"))
        for val in ("--page 0","--version ZZZ","--ot --nt","--unknown"):
            with self.assertRaises(BibleError):_parse_options(val)

    def test_line_budget(self):
        text=("á много漢字 ") * 180
        pieces=split_bytes(text)
        self.assertTrue(all(len(v.encode("utf-8"))<=320 for v in pieces))
        self.assertEqual(" ".join(pieces)," ".join(text.split()))
        self.assertEqual(split_bytes("a\r\n\x02b"),["a b"])

    def test_daily_store(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"daily.json"
            store=DailyStore(path)
            self.assertEqual(store.targets(),[])
            r=store.change("dalnet","#example",True,"14:00")
            now=datetime(2026,12,6,13,59,tzinfo=timezone.utc)
            self.assertFalse(store.claim(r,now))
            now=now.replace(hour=14,minute=0)
            self.assertTrue(store.claim(r,now))
            again=DailyStore(path)
            self.assertFalse(again.claim(again.targets()[0],now))
            again.change("systemhalt","#EXAMPLE",True,"14:00")
            self.assertEqual(len(again.targets()),1)
            self.assertFalse(again.claim(again.targets()[0],now))
            self.assertTrue(again.claim(again.targets()[0],now.replace(day=7)))
            again.change("systemhalt","#example",False)
            self.assertEqual(again.targets(),[])
            self.assertEqual(DailyStore(path).targets(),[])
