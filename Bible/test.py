"""Limnoria integration tests using the actual bundled text."""
from supybot.test import ChannelPluginTestCase
from supybot import conf, ircutils
import time

class BibleTestCase(ChannelPluginTestCase):
    plugins = ("Bible",)
    def setUp(self):
        super().setUp()
        conf.supybot.plugins.Bible.color.setValue(False)

    def testVerse(self):
        self.assertRegexp("bible John 3:16", r"John 3:16 \(KJV\).*For God so loved the world")

    def testAliasAndVersion(self):
        self.assertRegexp("bible 1 Cor 13:4 WEB",r"1 Corinthians 13:4 \(WEB\)")

    def testChapter(self):
        self.assertRegexp("bible Psalm 23",r"6 results \| Page 1/2")

    def testSearch(self):
        self.assertRegexp("bible search love --nt",r"KJV \| love \| NT")

    def testHistory(self):
        self.assertRegexp("bible history Babylonian exile",r"587/586 BCE")

    def testPerson(self):
        self.assertRegexp("bible person Moses",r"Moses \| Leader and lawgiver")

    def testPlace(self):
        self.assertRegexp("bible place Jerusalem",r"Jerusalem \| Royal and religious center")

    def testDaily(self):
        self.assertRegexp("bible daily",r"Bible Daily \| .*\(KJV\)")

    def testRandom(self):
        self.assertRegexp("bible random NT ASV",r"Bible Random \| .*\(ASV\)")

    def testError(self):
        self.assertRegexp("bible John 999:1",r"chapter 999 is unavailable")

    def testNotice(self):
        msg=self._feedMsg("bible John 3:16 --notice")
        self.assertEqual(msg.command,"NOTICE")
        self.assertEqual(msg.args[0],self.nick)
        self.assertIn("John 3:16",ircutils.stripFormatting(msg.args[1]))

    def testCompare(self):
        self.assertRegexp("bible compare John 3:16",r"Bible Compare \| John 3:16 \(KJV\)")

    def testBook(self):
        self.assertRegexp("bible book Romans",r"Romans \| New Testament \| 16 chapters")

    def testDictionary(self):
        self.assertRegexp("bible dictionary covenant",r"Bible Dictionary \| Covenant")

    def testContext(self):
        self.assertRegexp("bible context Romans 8:28",r"Romans 8:28 \| New Testament")

    def testConcordance(self):
        self.assertRegexp("bible concordance faith --version WEB",r"WEB \| faith \| All books \| Whole-word")

    def testVersions(self):
        self.assertRegexp("bible versions",r"KJV \| King James Version")

    def testTopic(self):
        self.assertRegexp("bible topic faith",r"Faith and trust")

    def testTimeline(self):
        self.assertRegexp("bible timeline",r"18 results \| Page 1/5")

    def testBadPage(self):
        self.assertRegexp("bible Psalm 23 --page 99",r"Choose page 1-2")

    def testStatus(self):
        self.assertRegexp("bible status",r"KJV: 31,103 verse records")
