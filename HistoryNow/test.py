from supybot.test import ChannelPluginTestCase

class HistoryNowTestCase(ChannelPluginTestCase):
    plugins = ('HistoryNow',)
    def test_today(self):
        self.assertRegexp('history', r'HistoryNow \| .* \| .* — .* \| .* — .* \| Wikipedia')
    def test_named_date(self):
        self.assertRegexp('history December 8', r'HistoryNow \| December 8 \| .*Wikipedia')
    def test_leap_date(self):
        self.assertRegexp('history 02-29', r'HistoryNow \| February 29 \| .*Wikipedia')
    def test_bad_date(self):
        self.assertRegexp('history 02-30', r'not a valid calendar date')
