from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin('NetworkEnforcer', True)

group=conf.registerPlugin('NetworkEnforcer')
for name,default,helptext in (
    ('network','','Exact configured Limnoria network name. Blank disables the console and monitors.'),
    ('ownerAccount','','Exact authenticated IRC services account of the Limnoria owner. Blank disables the console and monitors.'),
    ('alertChannel','#enforcer','Private staff alert channel.'),
    ('operatorNick','','Nickname used in trusted KILL notices. Blank disables KILL confirmation.'),
    ('serverSuffix','','Trusted IRC server hostname suffix, beginning with a dot. Blank disables server notice handling.'),
    ('operservHost','','Exact OperServ host, used to observe AKILL list replies. Blank disables result observation for that service.'),
):
    conf.registerGlobalValue(group,name,registry.String(default,helptext))
