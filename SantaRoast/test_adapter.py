"""Isolated command-adapter simulation; not a real Limnoria integration test."""
import importlib
import logging
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

def load_mock():
    framework = ModuleType("supybot")
    framework.__path__ = []
    class Plugin:
        log = logging.getLogger("SantaRoastMock")
        settings = dict(enabled=True, colors=True, userCooldown=0,
                        targetCooldown=0, channelCooldown=0)
        def registryValue(self, name, *args):
            return self.settings[name]
    framework.callbacks = SimpleNamespace(Plugin=Plugin)
    framework.conf = SimpleNamespace(
        registerPlugin=lambda *a: None,
        registerGlobalValue=lambda *a: None,
        registerChannelValue=lambda *a: None,
        supybot=SimpleNamespace(directories=SimpleNamespace(data=SimpleNamespace())),
    )
    framework.registry = SimpleNamespace(Boolean=lambda *a: None,
                                         NonNegativeInteger=lambda *a: None)
    framework.ircutils = SimpleNamespace(strEqual=lambda a,b:a.casefold()==b.casefold())
    commands = ModuleType("supybot.commands")
    commands.wrap = lambda func, spec: func
    commands.optional = lambda *args: args
    with patch.dict(sys.modules, {"supybot":framework, "supybot.commands":commands}):
        mod = importlib.import_module("SantaRoast.plugin")
    return framework, mod


class IRC:
    network = "dalnet"
    state = SimpleNamespace(channels={"#engineering":SimpleNamespace(users={"r1ck","Barry"})})
    def __init__(self): self.replies = []
    def isChannel(self, target): return target.startswith("#")
    def reply(self, line, **kwargs): self.replies.append((line, kwargs))


class AdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.framework, cls.module = load_mock()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.framework.conf.supybot.directories.data.dirize = lambda name: str(Path(temp.name)/name)
        self.plugin = self.module.Class()
        self.plugin.settings = dict(self.plugin.settings)
        self.irc = IRC()

    def run_cmd(self, text="", nick="r1ck", destination="#engineering"):
        self.plugin.santaroast(self.irc, SimpleNamespace(args=[destination],nick=nick), [], text)
        return self.irc.replies[-1]

    def test_valid_target(self):
        line, flags = self.run_cmd("tech barry")
        self.assertIn("Barry", line)
        self.assertIn("\x0304", line)
        self.assertFalse(flags.get("private", False))

    def test_nonmember(self):
        line, flags = self.run_cmd("NotInChannel")
        self.assertIn("present", line)
        self.assertTrue(flags["private"])

    def test_private_only_self(self):
        line, flags = self.run_cmd("Barry", destination="Flux")
        self.assertIn("only roast yourself", line)
        self.assertTrue(flags["private"])
        line, _ = self.run_cmd("", destination="Flux")
        self.assertIn("r1ck", line)

    def test_optout(self):
        self.run_cmd("optout", nick="Barry")
        line, flags = self.run_cmd("Barry")
        self.assertIn("opted out", line)
        self.assertTrue(flags["private"])

    def test_stats(self):
        self.run_cmd("Barry")
        line, flags = self.run_cmd("stats")
        self.assertIn("You sent: 1", line)
        self.assertTrue(flags["private"])
        line, flags = self.run_cmd("top")
        self.assertIn("Barry: 1", line)
        self.assertTrue(flags["private"])

    def test_disabled_channel(self):
        self.plugin.settings["enabled"] = False
        self.plugin.santaroast(self.irc, SimpleNamespace(args=["#engineering"],nick="r1ck"), [], "Barry")
        self.assertEqual(self.irc.replies, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
