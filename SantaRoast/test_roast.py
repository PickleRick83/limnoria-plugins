"""No Limnoria required: python3 SantaRoast/test_roast.py."""
import concurrent.futures
from pathlib import Path
import re
import tempfile
import unittest
import bank
import engine


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.sqlite3"
        self.store = engine.Store(self.path)

    def roast(self, sender="r1ck", target="Barry", category="general",
              network="dalnet", scope="#engineering", **kwargs):
        for k in ("user_cooldown", "target_cooldown", "channel_cooldown"):
            kwargs.setdefault(k, 0)
        return self.store.roast(network, scope, sender, target, category, **kwargs)

    def test_bank_unique(self):
        texts = [j[2] for k in bank.BANK for j in bank.pool(k)]
        self.assertEqual(len(set(texts)), bank.TOTAL)
        self.assertEqual(bank.TOTAL, 1200)
        self.assertEqual(len(bank.pool("tech")), 600)
        self.assertEqual(len(bank.pool("general")), 1080)
        self.assertNotIn("brutal", bank.ALIASES["general"])

    def test_parser(self):
        self.assertEqual(engine.parse("", "r1ck"), ("roast", "general", "r1ck"))
        self.assertEqual(engine.parse("Barry", "r1ck"), ("roast", "general", "Barry"))
        self.assertEqual(engine.parse("tech Barry", "r1ck"), ("roast", "tech", "Barry"))
        self.assertEqual(engine.parse("ELF", "r1ck"), ("roast", "elf", "r1ck"))
        self.assertEqual(engine.parse("optout", "r1ck")[0], "optout")
        with self.assertRaises(engine.RoastError): engine.parse("tech Barry extra", "r1ck")
        with self.assertRaises(engine.RoastError): engine.parse("top Barry", "r1ck")

    def test_invalid_nick(self):
        for nick in ("#evil", "foo bar", "a\x03b", "b\r\na", "a,b"):
            with self.assertRaises(engine.RoastError): self.roast(target=nick)
        self.assertEqual(self.store.stats("dalnet", "#engineering", "r1ck"), (0, 0, 0))

    def test_cooldowns(self):
        limits = dict(user_cooldown=15, target_cooldown=45, channel_cooldown=5)
        self.roast(now=100, **limits)
        with self.assertRaises(engine.RoastError):
            self.roast(target="Alice", now=106, **limits)
        with self.assertRaises(engine.RoastError):
            self.roast(sender="Alice", target="bARRY", scope="#other", now=120, **limits)
        with self.assertRaises(engine.RoastError):
            self.roast(sender="Alice", target="Carol", now=103, **limits)
        self.roast(now=145, **limits)
        self.assertEqual(self.store.stats("dalnet", "#engineering", "r1ck"), (2, 2, 0))

    def test_optout(self):
        self.store.opt("DALnet", "bARRY", True)
        with self.assertRaises(engine.RoastError): self.roast(target="Barry")
        self.roast(sender="Barry", target="Barry")
        self.store.opt("dalnet", "Barry", False)
        self.roast(target="Barry")
        self.assertEqual(self.store.stats("DALnet", "#ENGINEERING", "barry"), (2, 1, 2))

    def test_history_and_aliases(self):
        used = {self.roast(category="linux") for _ in range(60)}
        self.assertEqual(len(used), 60)
        self.store = engine.Store(self.path)  # Same data, new process instance.
        for _ in range(540):
            result = self.roast(category="tech")
            self.assertNotIn(result, used)
            used.add(result)
        self.assertEqual(len(used), 600)
        self.assertIn(self.roast(category="tech"), used)

    def test_scopes(self):
        self.roast()
        self.roast(scope="#other")
        self.roast(network="SystemHalt")
        self.roast(sender="r1ck", target="r1ck")
        self.assertEqual(self.store.stats("dalnet", "#engineering", "r1ck"), (2, 2, 1))
        self.assertEqual(self.store.stats("dalnet", "#other", "r1ck"), (1, 1, 0))
        self.assertEqual(self.store.top("systemhalt", "#engineering"), [("Barry", 1)])
        self.assertEqual(self.store.top("dalnet", "#engineering"), [("Barry", 1), ("r1ck", 1)])

    def test_casefold(self):
        self.assertEqual(engine.fold("[NICK]\\^"), engine.fold("{nick}|~"))

    def test_concurrent(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: self.roast(category="elf"), range(100)))
        self.assertEqual(len(set(results)), 100)
        self.assertEqual(self.store.stats("dalnet", "#engineering", "r1ck"), (100, 100, 0))

    def test_color_and_length(self):
        for category in bank.BANK:
            for kind, _, text in bank.pool(category):
                plain = engine.format_roast("A" * 64, kind, text, False)
                styled = engine.format_roast("A" * 64, kind, text, True)
                self.assertEqual(re.sub(r"\x03[0-9]{2}|[\x02\x0f]", "", styled), plain)
                self.assertTrue(styled.endswith("\x0f"))
                self.assertLessEqual(len(styled.encode()), 350)
                for color in ("04", "03", "07"):
                    self.assertIn("\x03" + color, styled)


if __name__ == "__main__":
    unittest.main(verbosity=2)
