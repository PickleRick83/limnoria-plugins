from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin('AutoOper', True)

group=conf.registerPlugin('AutoOper')
for name,default,helptext in (
    ('network','','Exact configured network name. Blank disables AutoOper.'),
    ('operName','','IRCd operator login name.'),
    ('expectedNick','','Expected IRC nickname.'),
    ('credentialFile','','Private local credential file path, owned by the bot user, mode 0600.'),
    ('alertChannel','#enforcer','Staff channel for success notification.'),
):
    conf.registerGlobalValue(group,name,registry.String(default,helptext))
