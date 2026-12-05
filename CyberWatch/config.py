from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin("CyberWatch", True)

CyberWatch=conf.registerPlugin("CyberWatch")
conf.registerGlobalValue(CyberWatch,"nvdKeyFile",registry.String("","Optional NVD API key file; absolute or relative to bot data directory. Empty means public API."))
conf.registerChannelValue(CyberWatch,"enabled",registry.Boolean(True,"Enable public CyberWatch commands in this channel."))
