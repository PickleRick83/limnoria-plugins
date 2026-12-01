###
# Copyright (c) 2002-2004, Jeremiah Fincher
# Copyright (c) 2009, James McCoy
# Copyright (c) 2010-2021, Valentin Lorentz
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
#   * Redistributions of source code must retain the above copyright notice,
#     this list of conditions, and the following disclaimer.
#   * Redistributions in binary form must reproduce the above copyright notice,
#     this list of conditions, and the following disclaimer in the
#     documentation and/or other materials provided with the distribution.
#   * Neither the name of the author of this software nor the name of
#     contributors to this software may be used to endorse or promote products
#     derived from this software without specific prior written consent.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED.  IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.
###

import functools
from unittest.mock import patch
import socket
import sys

import feedparser

from supybot.test import *
import supybot.conf as conf

xkcd_old = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>xkcd.com</title><link>http://xkcd.com/</link><description>xkcd.com: A webcomic of romance and math humor.</description><language>en</language><item><title>Snake Facts</title><link>http://xkcd.com/1398/</link><description>&lt;img src="http://imgs.xkcd.com/comics/snake_facts.png" title="Biologically speaking, what we call a 'snake' is actually a human digestive tract which has escaped from its host." alt="Biologically speaking, what we call a 'snake' is actually a human digestive tract which has escaped from its host." /&gt;</description><pubDate>Wed, 23 Jul 2014 04:00:00 -0000</pubDate><guid>http://xkcd.com/1398/</guid></item></channel></rss>
"""

xkcd_new = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>xkcd.com</title><link>http://xkcd.com/</link><description>xkcd.com: A webcomic of romance and math humor.</description><language>en</language><item><title>Telescopes: Refractor vs Reflector</title><link>http://xkcd.com/1791/</link><description>&lt;img src="http://imgs.xkcd.com/comics/telescopes_refractor_vs_reflector.png" title="On the other hand, the refractor's limited light-gathering means it's unable to make out shadow people or the dark god Chernabog." alt="On the other hand, the refractor's limited light-gathering means it's unable to make out shadow people or the dark god Chernabog." /&gt;</description><pubDate>Fri, 27 Jan 2017 05:00:00 -0000</pubDate><guid>http://xkcd.com/1791/</guid></item><item><title>Chaos</title><link>http://xkcd.com/1399/</link><description>&lt;img src="http://imgs.xkcd.com/comics/chaos.png" title="Although the oral exam for the doctorate was just 'can you do that weird laugh?'" alt="Although the oral exam for the doctorate was just 'can you do that weird laugh?'" /&gt;</description><pubDate>Fri, 25 Jul 2014 04:00:00 -0000</pubDate><guid>http://xkcd.com/1399/</guid></item><item><title>Snake Facts</title><link>http://xkcd.com/1398/</link><description>&lt;img src="http://imgs.xkcd.com/comics/snake_facts.png" title="Biologically speaking, what we call a 'snake' is actually a human digestive tract which has escaped from its host." alt="Biologically speaking, what we call a 'snake' is actually a human digestive tract which has escaped from its host." /&gt;</description><pubDate>Wed, 23 Jul 2014 04:00:00 -0000</pubDate><guid>http://xkcd.com/1398/</guid></item></channel></rss>
"""

not_well_formed = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0">
<channel>
	<title>this is missing a close tag
	<link>http://example.com/</link>
	<description>this dummy feed has no elements</description>
	<language>en</language>
</channel>
</rss>
"""

class MockResponse:
    headers = {}
    url = ''
    def read(self):
        return self._data.encode()

    def close(self):
        pass

    def geturl(self):
        return url

def mock_urllib(f):
    mock = MockResponse()

    @functools.wraps(f)
    def newf(self):
        with patch("urllib.request.OpenerDirector.open", return_value=mock):
            f(self, mock)

    return newf


url = 'http://www.advogato.org/rss/articles.xml'
class RSSTestCase(ChannelPluginTestCase):
    plugins = ('BatchedRSS', 'Plugin')

    timeout = 1

    def testRssAddBadName(self):
        self.assertError('batchedrss add "foo bar" %s' % url)

    def testCantAddFeedNamedRss(self):
        self.assertError('batchedrss add batchedrss %s' % url)

    def testCantRemoveMethodThatIsntFeed(self):
        self.assertError('batchedrss remove batchedrss')

    def testCantAddDuplicatedFeed(self):
        self.assertNotError('batchedrss add xkcd http://xkcd.com/rss.xml')
        try:
            self.assertError('batchedrss add xkcddup http://xkcd.com/rss.xml')
        finally:
            self.assertNotError('batchedrss remove xkcd')

    @mock_urllib
    def testRemoveAliasedFeed(self, mock):
        mock._data = xkcd_old
        try:
            self.assertNotError('batchedrss announce add http://xkcd.com/rss.xml')

            self.assertNoResponse(' ', timeout=0.1)
            self.assertNotError('batchedrss add xkcd http://xkcd.com/rss.xml')
        finally:
            self.assertNotError('batchedrss announce remove http://xkcd.com/rss.xml')
            self.assertNotError('batchedrss remove xkcd')
        self.assertEqual(self.irc.getCallback('BatchedRSS').feed_names, {})
        self.assertIsNone(self.irc.getCallback('BatchedRSS').get_feed('http://xkcd.com/rss.xml'))

    @mock_urllib
    def testChangeUrl(self, mock):
        try:
            self.assertNotError('batchedrss add xkcd http://xkcd.com/rss.xml')
            self.assertNotError('batchedrss remove xkcd')
            self.assertNotError('batchedrss add xkcd https://xkcd.com/rss.xml')
            self.assertRegexp('help xkcd', 'https://')
        finally:
            self._feedMsg('batchedrss remove xkcd')

    @mock_urllib
    def testChangeName(self, mock):
        try:
            self.assertNotError('batchedrss add xkcd http://xkcd.com/rss.xml')
            self.assertNotError('batchedrss remove xkcd')
            self.assertNotError('batchedrss add xkcd2 http://xkcd.com/rss.xml')
            self.assertRegexp('help xkcd2', 'http://xkcd.com')
        finally:
            self._feedMsg('batchedrss remove xkcd')
            self._feedMsg('batchedrss remove xkcd2')

    @mock_urllib
    def testReloadNoDelay(self, mock):
        # https://github.com/progval/Limnoria/issues/922
        mock._data = xkcd_old
        timeFastForward(1.1)
        try:
            with conf.supybot.plugins.BatchedRSS.waitPeriod.context(1):
                self.assertNotError('batchedrss add xkcd http://xkcd.com/rss.xml')
                self.assertRegexp('xkcd', 'Snake Facts')
                self.assertNotError('reload BatchedRSS')
                self.assertRegexp('xkcd', 'Snake Facts')
        finally:
            self._feedMsg('batchedrss announce remove xkcd')
            self._feedMsg('batchedrss remove xkcd')

    @mock_urllib
    def testFeedSpecificFormat(self, mock):
        mock._data = xkcd_old
        timeFastForward(1.1)
        try:
            self.assertNotError('batchedrss add xkcd http://xkcd.com/rss.xml')
            self.assertNotError('batchedrss add xkcdsec https://xkcd.com/rss.xml')
            self.assertNotError('config plugins.BatchedRSS.feeds.xkcd.format foo')
            self.assertRegexp('config plugins.BatchedRSS.feeds.xkcd.format', 'foo')
            self.assertRegexp('xkcd', 'foo')
            self.assertNotRegexp('xkcdsec', 'foo')
        finally:
            self._feedMsg('batchedrss remove xkcd')
            self._feedMsg('batchedrss remove xkcdsec')

    @mock_urllib
    def testDescription(self, mock):
        timeFastForward(1.1)
        with conf.supybot.plugins.BatchedRSS.format.context('$description'):
            mock._data = xkcd_new
            self.assertRegexp('batchedrss http://xkcd.com/rss.xml',
                    'On the other hand, the refractor\'s')

    @mock_urllib
    def testAtomContentHtmlOnly(self, mock):
        timeFastForward(1.1)
        mock._data = """
<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/" xml:lang="en-US">
  <title>Recent Commits to anope:2.0</title>
  <updated>2023-10-04T16:14:39Z</updated>
  <entry>
    <title>title with &lt;pre&gt;HTML&lt;/pre&gt;</title>
    <updated>2023-10-04T16:14:39Z</updated>
    <content type="html">
      content with &lt;pre&gt;HTML&lt;/pre&gt;
    </content>
  </entry>
</feed>"""
        with conf.supybot.plugins.BatchedRSS.format.context('$content'):
            self.assertRegexp('batchedrss https://example.org',
                    'content with HTML')
        with conf.supybot.plugins.BatchedRSS.format.context('$description'):
            self.assertRegexp('batchedrss https://example.org',
                    'content with HTML')

    @mock_urllib
    def testAtomContentXhtmlOnly(self, mock):
        timeFastForward(1.1)
        mock._data = """
<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/" xml:lang="en-US">
  <title>Recent Commits to anope:2.0</title>
  <updated>2023-10-04T16:14:39Z</updated>
  <entry>
    <title>title with &lt;pre&gt;HTML&lt;/pre&gt;</title>
    <updated>2023-10-04T16:14:39Z</updated>
    <content type="xhtml">
      <div xmlns="http://www.w3.org/1999/xhtml">
        content with <pre>XHTML</pre>
      </div>
    </content>
  </entry>
</feed>"""
        with conf.supybot.plugins.BatchedRSS.format.context('$content'):
            self.assertRegexp('batchedrss https://example.org',
                    'content with XHTML')
        with conf.supybot.plugins.BatchedRSS.format.context('$description'):
            self.assertRegexp('batchedrss https://example.org',
                    'content with XHTML')

    @mock_urllib
    def testAtomContentHtmlAndPlaintext(self, mock):
        timeFastForward(1.1)
        mock._data = """
<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/" xml:lang="en-US">
  <title>Recent Commits to anope:2.0</title>
  <updated>2023-10-04T16:14:39Z</updated>
  <entry>
    <title>title with &lt;pre&gt;HTML&lt;/pre&gt;</title>
    <updated>2023-10-04T16:14:39Z</updated>
    <!-- Atom spec says multiple contents is invalid, feedparser says it's not.
         I like having the option, so let's make sure we support it. -->
    <content type="html">
      content with &lt;pre&gt;HTML&lt;/pre&gt;
    </content>
    <content type="text">
      content with plaintext
    </content>
  </entry>
</feed>"""
        with conf.supybot.plugins.BatchedRSS.format.context('$content'):
            self.assertRegexp('batchedrss https://example.org',
                    'content with plaintext')
        with conf.supybot.plugins.BatchedRSS.format.context('$description'):
            self.assertRegexp('batchedrss https://example.org',
                    'content with plaintext')

    @mock_urllib
    def testAtomContentPlaintextAndHtml(self, mock):
        timeFastForward(1.1)
        mock._data = """
<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/" xml:lang="en-US">
  <title>Recent Commits to anope:2.0</title>
  <updated>2023-10-04T16:14:39Z</updated>
  <entry>
    <title>title with &lt;pre&gt;HTML&lt;/pre&gt;</title>
    <updated>2023-10-04T16:14:39Z</updated>
    <!-- Atom spec says multiple contents is invalid, feedparser says it's not.
         I like having the option, so let's make sure we support it. -->
    <content type="text">
      content with plaintext
    </content>
    <content type="html">
      content with &lt;pre&gt;HTML&lt;/pre&gt;
    </content>
  </entry>
</feed>"""
        with conf.supybot.plugins.BatchedRSS.format.context('$content'):
            self.assertRegexp('batchedrss https://example.org',
                    'content with plaintext')
        with conf.supybot.plugins.BatchedRSS.format.context('$description'):
            self.assertRegexp('batchedrss https://example.org',
                    'content with plaintext')

    @mock_urllib
    def testRssDescriptionHtml(self, mock):
        timeFastForward(1.1)
        mock._data = """
<?xml version="1.0" encoding="utf-8"?>
<rss xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:foaf="http://xmlns.com/foaf/0.1/" xmlns:og="http://ogp.me/ns#" xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#" xmlns:schema="http://schema.org/" xmlns:sioc="http://rdfs.org/sioc/ns#" xmlns:sioct="http://rdfs.org/sioc/types#" xmlns:skos="http://www.w3.org/2004/02/skos/core#" xmlns:xsd="http://www.w3.org/2001/XMLSchema#" version="2.0">
  <channel>
    <title>feed title</title>
    <description/>
    <language>en</language>
    <item>
    <title>title with &lt;pre&gt;HTML&lt;/pre&gt;</title>
    <description>description with &lt;pre&gt;HTML&lt;/pre&gt;</description>
    </item>
  </channel>
</feed>"""
        with conf.supybot.plugins.BatchedRSS.format.context('$description'):
            self.assertRegexp('batchedrss https://example.org',
                    'description with HTML')

    @mock_urllib
    def testFeedAttribute(self, mock):
        timeFastForward(1.1)
        with conf.supybot.plugins.BatchedRSS.format.context('$feed_title: $title'):
            mock._data = xkcd_new
            self.assertRegexp('batchedrss http://xkcd.com/rss.xml',
                              r'xkcd\.com: Telescopes')

    @mock_urllib
    def testBadlyFormedFeedWithNoItems(self, mock):
        # This combination will cause the RSS command to show the last parser
        # error.
        timeFastForward(1.1)
        mock._data = not_well_formed
        self.assertRegexp('batchedrss http://example.com/',
                          'Parser error: .*mismatch')

    def testSocketError(self):
        class MockResponse:
            headers = {}
            url = ''
            def read(self):
                raise socket.error("oh no")

            def close(self):
                pass
        mock = MockResponse()
        with patch("urllib.request.OpenerDirector.open", return_value=mock):
            timeFastForward(1.1)
            self.assertRegexp('batchedrss http://example.com/',
                              'Parser error: .*oh no')

    if network:
        timeout = 5  # Note this applies also to the above tests

        def testRssinfo(self):
            timeFastForward(1.1)
            self.assertNotError('batchedrss info %s' % url)
            self.assertNotError('batchedrss add advogato %s' % url)
            self.assertNotError('batchedrss info advogato')
            self.assertNotError('batchedrss info AdVogATo')
            self.assertNotError('batchedrss remove advogato')

        def testRssinfoDoesTimeProperly(self):
            timeFastForward(1.1)
            self.assertNotRegexp('batchedrss info http://slashdot.org/slashdot.rss',
                                 '-1 years')

        def testAnnounceAdd(self):
            timeFastForward(1.1)
            self.assertNotError('batchedrss add advogato %s' % url)
            self.assertNotError('batchedrss announce add advogato')
            self.assertRegexp('batchedrss announce channels advogato', 'advogato is announced to.*%s%s' % (self.irc.network, self.channel))

            self.assertNotRegexp('batchedrss announce', r'ValueError')

            self.assertNotError('batchedrss announce remove advogato')
            self.assertRegexp('batchedrss announce channels advogato', 'advogato is not announced to any channels')

            self.assertNotError('batchedrss remove advogato')
            self.assertRegexp('batchedrss announce channels advogato', 'Unknown feed')

        def testRss(self):
            timeFastForward(1.1)
            self.assertNotError('batchedrss %s' % url)
            m = self.assertNotError('batchedrss %s 2' % url)
            self.assertEqual(m.args[1].count(' | '), 1)

        def testRssRandom(self):
            timeFastForward(1.1)
            self.assertNotError('batchedrss --random %s' % url)
            m = self.assertNotError('batchedrss --random %s 2' % url)
            self.assertEqual(m.args[1].count(' | '), 1)

        def testRssAdd(self):
            timeFastForward(1.1)
            self.assertNotError('batchedrss add advogato %s' % url)
            self.assertNotError('advogato')
            self.assertNotError('batchedrss advogato')
            self.assertNotError('batchedrss remove advogato')
            self.assertNotRegexp('list BatchedRSS', 'advogato')
            self.assertError('advogato')
            self.assertError('batchedrss advogato')

        def testNonAsciiFeeds(self):
            timeFastForward(1.1)
            self.assertNotError('batchedrss http://www.heise.de/newsticker/heise.rdf')
            self.assertNotError('batchedrss info http://br-linux.org/main/index.xml')



# vim:set shiftwidth=4 softtabstop=4 expandtab textwidth=79:


class BatchedAnnouncementTestCase(ChannelPluginTestCase):
    plugins = ('BatchedRSS', 'RSS')
    timeout = 1

    def testCoexistsWithBuiltinRSS(self):
        builtin = self.irc.getCallback('RSS')
        batched = self.irc.getCallback('BatchedRSS')
        self.assertIsNotNone(builtin)
        self.assertIsNotNone(batched)
        self.assertTrue(builtin.isCommandMethod('rss'))
        self.assertTrue(batched.isCommandMethod('batchedrss'))
        self.assertFalse(batched.isCommandMethod('rss'))

    def testPrefetchAndPublishBoundaries(self):
        from . import plugin
        callback = self.irc.getCallback('BatchedRSS')
        settings = conf.supybot.plugins.BatchedRSS
        with settings.waitPeriod.context(960), \
                patch.object(plugin, '_RSS_CYCLE_ANCHOR', 100), \
                patch.object(plugin, '_RSS_FETCH_STARTED_CYCLE', -1), \
                patch.object(plugin, '_RSS_FETCH_WORKING', False), \
                patch.object(callback, 'pending_announcements', []), \
                patch.object(plugin.time, 'monotonic') as clock, \
                patch.object(plugin.threading, 'Thread') as worker, \
                patch.object(callback, 'update_feeds', return_value=True) as fetch, \
                patch.object(callback, '_drain_pending_announcements') as drain:
            clock.return_value = 939
            callback._batch_refresh_tick()
            worker.assert_not_called()
            drain.assert_not_called()

            clock.return_value = 940
            callback._batch_refresh_tick()
            worker.return_value.start.assert_called_once()
            worker.call_args.kwargs['target']()
            fetch.assert_called_once_with(force=True)
            drain.assert_not_called()

            clock.return_value = 1060
            callback._batch_refresh_tick()
            drain.assert_called_once()
            drain.reset_mock()
            clock.return_value = 1540
            callback._batch_refresh_tick()
            drain.assert_not_called()

    @mock_urllib
    def testBatchesRespectNetworkAndHeadlineLimit(self, mock):
        from . import plugin
        mock._data = xkcd_new
        callback = self.irc.getCallback('BatchedRSS')
        channel = self.channel
        settings = conf.supybot.plugins.BatchedRSS
        with patch.object(callback, 'pending_announcements', []), \
                patch.object(plugin, '_SHARED_RSS_INFLIGHT', {}), \
                patch.object(plugin, '_SHARED_RSS_LAST_SENT', {}), \
                patch.object(plugin, '_SHARED_RSS_RETRY_AFTER', {}), \
                patch.object(callback, '_save_pending_announcements'), \
                patch.object(callback, '_save_rotation'), \
                patch.object(callback, '_flush'), \
                patch.object(callback, '_channel_ready_for_rss', return_value=True), \
                patch.object(callback, '_deliver_formatted') as deliver:
            self.assertNotError('batchedrss addfeed testbatch NEWS http://xkcd.com/rss.xml')
            try:
                with settings.maximumAnnounceHeadlines.get(channel).context(2):
                    with settings.announceNetworks.context(['unlisted']):
                        callback.update_feeds(force=True)
                        self.assertEqual(callback.pending_announcements, [])
                    with settings.announceNetworks.context([self.irc.network.upper()]):
                        callback.update_feeds(force=True)
                        pending = callback.pending_announcements
                        self.assertEqual(len(pending), 2)
                        self.assertTrue(all(item['network'] == self.irc.network for item in pending))
                        callback.announce_feeds([callback.get_feed('testbatch')])
                        self.assertEqual(len({callback._pending_key(item) for item in pending}), len(pending))
                        deliver.assert_not_called()
                    with settings.announceNetworks.context(['unlisted']):
                        callback._drain_pending_announcements()
                        deliver.assert_not_called()
                    with settings.announceNetworks.context([self.irc.network]):
                        callback._drain_pending_announcements()
                        deliver.assert_called_once()
                        callback.do404(self.irc, ircmsgs.IrcMsg(
                            command='404', args=(self.irc.nick, channel, 'Cannot send')))
                        self.assertIn((self.irc.network, channel), plugin._SHARED_RSS_RETRY_AFTER)
                        callback._drain_pending_announcements()
                        deliver.assert_called_once()
            finally:
                self.assertNotError('batchedrss removefeed testbatch all')
