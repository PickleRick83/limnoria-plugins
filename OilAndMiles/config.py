from supybot import conf, registry


def configure(advanced):
    conf.registerPlugin("OilAndMiles", True)


plugin = conf.registerPlugin("OilAndMiles")

conf.registerGlobalValue(plugin, "relayChannels", registry.CommaSeparatedListOfStrings(
    ["#engineering"], "Channels where incoming DALnet/SystemHalt relay copies are ignored."
))
conf.registerGlobalValue(plugin, "dalnetNetworks", registry.CommaSeparatedListOfStrings(
    ["dalnet"], "Limnoria network names for the DALnet side of the relay."
))
conf.registerGlobalValue(plugin, "dalnetRelayNick", registry.String(
    "SH-Link", "Clientbot nickname that delivers mirrored commands to DALnet."
))
conf.registerGlobalValue(plugin, "systemhaltNetworks", registry.CommaSeparatedListOfStrings(
    ["system", "systemhalt"], "Limnoria network names for the SystemHalt side of the relay."
))
conf.registerGlobalValue(plugin, "systemhaltRelaySuffix", registry.String(
    "|DALnet", "Suffix on DALnet users mirrored into SystemHalt."
))
