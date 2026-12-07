"""Actual Limnoria IRC frame integration tests."""
import time
from supybot.test import ChannelPluginTestCase
from supybot import conf,ircmsgs,ircutils
from .core import question

class QuizArenaTestCase(ChannelPluginTestCase):
    plugins=("QuizArena",)
    def setUp(self):
        super().setUp()
        conf.supybot.plugins.QuizArena.color.setValue(False)
        # The test IRC simulates a connected channel, but normally the testing
        # client joins itself to get permissions. Ensure the bot is present.
        self.irc.afterConnect=True
        if self.irc.nick not in self.irc.state.channels[self.channel].users:
            self.irc.state.channels[self.channel].users.add(self.irc.nick)
        self.nick="Rick"
        self.prefix="Rick!user@host.domain.tld"
        self.irc.state.channels[self.channel].users.add(self.nick)
        self.cb=self.irc.getCallback("QuizArena")
    def testBank(self):
        self.assertRegexp("quiz bank",r"10000 questions.*25 categories")
    def testHelp(self):
        self.assertRegexp("quiz help",r"start.*join.*hint")
    def testDirectAnswer(self):
        self.cb._bank=[question("Astronomy",3,"Which planet is home to Olympus Mons?","Mars",("red planet",),("Reddish.","Starts with M."))]
        self.assertRegexp("quiz start 1",r"New classic game")
        # Drain the lobby instructions, then open the question synchronously
        # without a 30-second sleep.
        with self.cb._lock:
            game=next(iter(self.cb._games.values()))
            self.cb._tick(game,game.due)
            game.opened=time.monotonic()
            game.due=game.opened+45
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            m=self.irc.takeMsg()
            if m is None:break
        self.irc.feedMsg(ircmsgs.privmsg(self.channel,"Jupiter",prefix="Ben!user@host"))
        self.assertEqual(game.phase,"question")
        self.assertIsNone(self.irc.takeMsg())
        self.irc.feedMsg(ircmsgs.privmsg(self.channel,"mArS!",prefix="Ben!user@host"))
        self.assertTrue(game.completed)
        self.assertEqual(game.players[self.irc.network.casefold()+":ben"].points,300)
        m=self.irc.takeMsg()
        self.assertIsNotNone(m)
        self.assertIn("CORRECT",ircutils.stripFormatting(m.args[1]))
        self.assertIn("Ben",m.args[1])
        self.assertEqual(self.cb._store.stats(game.scope,self.irc.network.casefold()+":ben")["points"],300)
    def testNotice(self):
        msg=self._feedMsg("quiz bank --notice")
        self.assertEqual(msg.command,"NOTICE")
        self.assertEqual(msg.args[0],self.nick)
    def testStatus(self):
        self.assertRegexp("quiz status",r"Independent.*Idle")

    def testSharedRelayAnswer(self):
        from supybot.test import getTestIrc
        peer=getTestIrc("testnet2")
        peer.afterConnect=True
        peer.feedMsg(ircmsgs.join(self.channel,prefix=f"{peer.nick}!bot@local.test"))
        while peer.takeMsg():pass
        old=conf.supybot.plugins.QuizArena.relayGroups()
        conf.supybot.plugins.QuizArena.relayGroups.setValue(f"test:{self.channel},testnet2:{self.channel}")
        try:
            self.cb._bank=[question("Astronomy",3,"Which planet is home to Olympus Mons?","Mars",(),("Reddish.","Starts with M."))]
            self.assertRegexp("quiz start 1",r"New classic game")
            with self.cb._lock:
                game=next(iter(self.cb._games.values()))
                self.cb._tick(game,game.due)
                game.opened=time.monotonic();game.due=game.opened+45
            while self.irc.takeMsg():pass
            peer.feedMsg(ircmsgs.privmsg(self.channel,"MARS",prefix="RelayBot!relay@host"))
            self.assertEqual(game.phase,"question")
            peer.feedMsg(ircmsgs.privmsg(self.channel,"MARS",prefix="Rick|test!relay@host"))
            self.assertEqual(game.phase,"question")
            peer.feedMsg(ircmsgs.privmsg(self.channel,"mars",prefix="Ben!user@host"))
            self.assertTrue(game.completed)
            self.assertEqual(game.players["testnet2:ben"].points,300)
            m=self.irc.takeMsg();self.assertIsNotNone(m)
            self.assertIn("Ben@testnet2",m.args[1])
            self.assertIsNone(peer.takeMsg())
        finally:
            conf.supybot.plugins.QuizArena.relayGroups.setValue(old)

    def testDailyOwnerSettings(self):
        from unittest.mock import patch
        from supybot import ircdb
        original=ircdb.checkCapability
        def checks(prefix,capability,*a,**k):
            return True if capability=="owner" else original(prefix,capability,*a,**k)
        with patch("QuizArena.plugin.ircdb.checkCapability",side_effect=checks):
            msg=self._feedMsg("quiz daily on 23:59")
            self.assertEqual(msg.command,"NOTICE")
            self.assertIn("Scheduled daily: ON",msg.args[1])
            msg=self._feedMsg("quiz daily off")
            self.assertEqual(msg.command,"NOTICE")
            self.assertIn("Scheduled daily: OFF",msg.args[1])

    def testDefaultColors(self):
        conf.supybot.plugins.QuizArena.color.setValue(True)
        try:
            for label in ("Game","Question","Hint","Correct","Time","Score","Winner","Error"):
                line=self.cb._format(label,"example")[0]
                self.assertIn("\x03",line)
                self.assertEqual(ircutils.stripFormatting(line),f"QuizArena {label.upper()} | example")
            msg=self._feedMsg("quiz start 1")
            self.assertIn("New classic game",ircutils.stripFormatting(msg.args[1]))
        finally:
            conf.supybot.plugins.QuizArena.color.setValue(False)

    def testScheduledDaily(self):
        with self.cb._lock:
            self.cb.setRegistryValue("dailyTime","00:00",self.channel,self.irc.network)
            self.cb.setRegistryValue("autoDaily",True,self.channel,self.irc.network)
            try:
                self.cb._scheduled_daily(time.monotonic())
                game=next(iter(self.cb._games.values()))
                self.assertEqual(game.mode,"daily")
                self.assertEqual(game.players,{})
                self.cb._games.clear()
                self.cb._scheduled_daily(time.monotonic())
                self.assertFalse(self.cb._games)
            finally:
                self.cb.setRegistryValue("autoDaily",False,self.channel,self.irc.network)
