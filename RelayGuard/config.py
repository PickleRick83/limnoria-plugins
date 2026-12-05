from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin("RelayGuard", True)

RelayGuard=conf.registerPlugin("RelayGuard")
conf.registerGlobalValue(RelayGuard,"enabled",registry.Boolean(False,"Enable incoming relay-copy filtering."))
conf.registerGlobalValue(RelayGuard,"channels",registry.String("","Comma- or whitespace-separated matching channel names. Use * only to cover all shared channel names."))
conf.registerGlobalValue(RelayGuard,"relayNetwork",registry.String("","Limnoria network receiving relayed messages from a clientbot."))
conf.registerGlobalValue(RelayGuard,"relayNick",registry.String("","Relay client nickname on the relay network."))
conf.registerGlobalValue(RelayGuard,"peerNetwork",registry.String("","Limnoria network receiving mirrored users."))
conf.registerGlobalValue(RelayGuard,"peerNickSuffix",registry.String("","Mirrored nickname suffix on the peer network."))
