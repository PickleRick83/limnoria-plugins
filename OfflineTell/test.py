from supybot.test import ChannelPluginTestCase
from supybot import ircmsgs, conf
from unittest.mock import patch
import re


class OfflineTellTestCase(ChannelPluginTestCase):
    plugins = ('OfflineTell',)

    def setUp(self):
        super().setUp()
        self.bot = self.irc.getCallback('OfflineTell')
        self.remote = 'Alice!u@example.net'

    def tearDown(self):
        with self.bot.db:
            for table in ('memos','limits'):
                self.bot.db.execute('DELETE FROM '+table)
        super().tearDown()

    def testSpeak(self):
        self.assertRegexp('offlinetell tell aLiCE bring tea', 'queued')
        self.irc.feedMsg(ircmsgs.privmsg(self.channel,'hello',prefix=self.remote))
        result = self.irc.takeMsg()
        self.assertEqual(result.command,'NOTICE')
        self.assertEqual(result.args[0],'Alice')
        self.assertIn('bring tea', result.args[1])
        self.assertEqual(self.bot.db.execute('SELECT COUNT(*) FROM memos').fetchone()[0],0)

    def testJoin(self):
        self.assertRegexp('offlinetell tell Alice welcome home', 'queued')
        self.irc.feedMsg(ircmsgs.join(self.channel,prefix=self.remote))
        result = self.irc.takeMsg()
        self.assertEqual(result.command,'NOTICE')
        self.assertIn('welcome home',result.args[1])

    def testHere(self):
        self.assertRegexp('tellhere Alice welcome home', 'publicly')
        self.irc.feedMsg(ircmsgs.privmsg('#another','hi',prefix=self.remote))
        self.assertIsNone(self.irc.takeMsg())
        self.irc.feedMsg(ircmsgs.privmsg(self.channel,'hi',prefix=self.remote))
        result = self.irc.takeMsg()
        self.assertEqual(result.command,'PRIVMSG')
        self.assertEqual(result.args[0],self.channel)
        self.assertIn('welcome home',result.args[1])

    def testUndo(self):
        reply = self.getMsg('offlinetell tell Alice undo this')
        ident = re.search(r'#(\d+)',reply.args[1]).group(1)
        self.assertRegexp('untell '+ident,'No matching',frm='Bob!b@example.net')
        self.assertRegexp('untell '+ident,'cancelled')

    def testBadNick(self):
        self.assertError('offlinetell tell A* hi')
        self.assertError('offlinetell tell test test')
        self.assertError('offlinetell tell Alice,Bob hi')

    def testLength(self):
        self.assertError('offlinetell tell Alice '+('a'*241))

    def testNoPrivateToPublic(self):
        self.assertError('tellhere Alice secret',private=True)

    def testPrivateSubmission(self):
        self.assertRegexp('offlinetell tell Alice meeting moved','queued',private=True)
        self.irc.feedMsg(ircmsgs.privmsg('#another','hello',prefix=self.remote))
        m=self.irc.takeMsg()
        self.assertEqual((m.command,m.args[0]),('NOTICE','Alice'))

    def testDisabledJoin(self):
        self.assertRegexp('offlinetell tell Alice wait','queued')
        with patch.object(self.bot,'registryValue',return_value=False):
            self.bot.doJoin(self.irc,ircmsgs.join(self.channel,prefix=self.remote))
        self.assertIsNone(self.irc.takeMsg())
        self.irc.feedMsg(ircmsgs.privmsg(self.channel,'hello',prefix=self.remote))
        self.assertIn('wait',self.irc.takeMsg().args[1])

    def testFailedQueue(self):
        self.assertRegexp('offlinetell tell Alice retry me','queued')
        msg=ircmsgs.privmsg(self.channel,'hey',prefix=self.remote)
        with patch.object(self.irc,'queueMsg',return_value=False):
            self.bot.doPrivmsg(self.irc,msg)
        self.bot.doPrivmsg(self.irc,msg)
        self.assertIn('retry me',self.irc.takeMsg().args[1])

    def testNetworkIsolation(self):
        self.assertRegexp('offlinetell tell Alice test','queued')
        with patch.object(self.irc,'network','other-net'):
            self.bot.doJoin(self.irc,ircmsgs.join(self.channel,prefix=self.remote))
        self.assertIsNone(self.irc.takeMsg())
        self.assertEqual(self.bot.db.execute('SELECT COUNT(*) FROM memos').fetchone()[0],1)

    def testExpired(self):
        self.assertRegexp('offlinetell tell Alice old','queued')
        with self.bot.db:
            self.bot.db.execute('UPDATE memos SET expires=1')
        self.bot.doJoin(self.irc,ircmsgs.join(self.channel,prefix=self.remote))
        self.assertIsNone(self.irc.takeMsg())

    def testRestart(self):
        self.assertRegexp('offlinetell tell Alice saved','queued')
        # Another instance opens the same persistent database.
        instance=type(self.bot)(self.irc)
        try:
            instance.doJoin(self.irc,ircmsgs.join(self.channel,prefix=self.remote))
            self.assertIn('saved',self.irc.takeMsg().args[1])
        finally:
            instance.die()

    def testBurstLimit(self):
        for nick in ['Ann','Bob','Carl','Dan','Erin']:
            self.assertRegexp('offlinetell tell '+nick+' hello','queued')
        self.assertRegexp('offlinetell tell Fern hello','per minute')

    def testFullAndOrder(self):
        for i in range(5):
            self.assertRegexp('offlinetell tell Alice line%d'%i,'queued')
        self.assertRegexp('offlinetell tell Alice limit','full',frm='Bob!b@example.net')
        self.bot.doJoin(self.irc,ircmsgs.join(self.channel,prefix=self.remote))
        for i in range(5):
            self.assertIn('line%d'%i,self.irc.takeMsg().args[1])
        self.bot.doPrivmsg(self.irc,ircmsgs.privmsg(self.channel,'hi',prefix=self.remote))
        self.assertIsNone(self.irc.takeMsg())

    def testCtcpIgnored(self):
        self.assertRegexp('offlinetell tell Alice hello','queued')
        self.bot.doPrivmsg(self.irc,ircmsgs.privmsg(self.channel,'\x01VERSION\x01',prefix=self.remote))
        self.assertIsNone(self.irc.takeMsg())

    def testPublicDisabled(self):
        self.assertRegexp('tellhere Alice hello','queued')
        with patch.object(self.bot,'registryValue',return_value=False):
            self.bot.doPrivmsg(self.irc,ircmsgs.privmsg(self.channel,'hi',prefix=self.remote))
        self.assertEqual(self.irc.takeMsg().command,'NOTICE')

    def testDefaultCommand(self):
        self.assertNotError('owner defaultplugin tell OfflineTell')
        try:
            self.assertRegexp('tell Alice tea at five','queued')
        finally:
            self.assertNotError('owner defaultplugin --remove tell')
