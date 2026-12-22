from supybot import conf, registry


def configure(advanced):
    conf.registerPlugin('OfflineTell', True)


OfflineTell = conf.registerPlugin('OfflineTell')
conf.registerGlobalValue(OfflineTell, 'onJoin', registry.Boolean(
    True, 'Deliver on JOIN as well as PRIVMSG.'))
conf.registerChannelValue(OfflineTell, 'allowPublic', registry.Boolean(
    True, 'Allow tellhere in this channel. Existing public memos fall back to NOTICE if disabled.'))
conf.registerGlobalValue(OfflineTell, 'expiryDays', registry.PositiveInteger(
    30, 'Days before an undelivered memo expires, capped at 365.'))
