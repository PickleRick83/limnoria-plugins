from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin("HamRadio", True)

HamRadio = conf.registerPlugin("HamRadio")
conf.registerChannelValue(HamRadio, "enabled", registry.Boolean(True, "Enable ham radio commands."))
conf.registerGlobalValue(HamRadio, "relayFilter", registry.Boolean(False, "Suppress known relayed command echoes."))
for name in ("relayChannel", "relayNetwork", "relayNick", "peerNetwork", "peerNickSuffix"):
    conf.registerGlobalValue(HamRadio, name, registry.String("", "Optional IRC relay configuration."))
