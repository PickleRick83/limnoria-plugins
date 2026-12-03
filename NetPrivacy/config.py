from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin("NetPrivacy", True)

NetPrivacy = conf.registerPlugin("NetPrivacy")
conf.registerGlobalValue(NetPrivacy, "cacheSeconds", registry.Integer(300, "IP lookup cache lifetime in seconds."))
conf.registerGlobalValue(NetPrivacy, "relayFilter", registry.Boolean(True, "Suppress commands echoed by the configured relay in the configured channel."))
conf.registerGlobalValue(NetPrivacy, "relayChannel", registry.String("#engineering", "Relayed channel name."))
conf.registerGlobalValue(NetPrivacy, "relayNetwork", registry.String("dalnet", "Client relay network name."))
conf.registerGlobalValue(NetPrivacy, "relayNick", registry.String("SH-Link", "Client relay nickname."))
conf.registerGlobalValue(NetPrivacy, "peerNetwork", registry.String("system", "Peer IRC network name."))
conf.registerGlobalValue(NetPrivacy, "peerNickSuffix", registry.String("|dalnet", "Relayed nickname suffix on the peer network."))
