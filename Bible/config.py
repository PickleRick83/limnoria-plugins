from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin("Bible", True)

Bible = conf.registerPlugin("Bible")
conf.registerChannelValue(Bible, "enabled", registry.Boolean(True, "Enable Bible commands in this channel."))
conf.registerChannelValue(Bible, "defaultVersion", registry.String("KJV", "Default Bible translation: KJV, WEB or ASV."))
conf.registerGlobalValue(Bible, "color", registry.Boolean(True, "Use IRC colors and bold formatting."))
