from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin("DuckMarsh", True)

DuckMarsh=conf.registerPlugin("DuckMarsh")
conf.registerChannelValue(DuckMarsh,"enabled",registry.Boolean(False,"Opt in to automatic marsh encounters in this channel."))
conf.registerChannelValue(DuckMarsh,"spawnMin",registry.PositiveInteger(600,"Minimum seconds between encounters, clamped to 15–3600."))
conf.registerChannelValue(DuckMarsh,"spawnMax",registry.PositiveInteger(3600,"Maximum seconds between encounters, clamped to spawnMin–3600."))
conf.registerChannelValue(DuckMarsh,"encounterSeconds",registry.PositiveInteger(90,"Time to interact with an encounter, clamped to 20–120 seconds."))
conf.registerGlobalValue(DuckMarsh,"color",registry.Boolean(True,"Use IRC bold and color formatting."))
conf.registerGlobalValue(DuckMarsh,"relayGroups",registry.String("","Explicit groups of shared network:#channel endpoints. First is the single announcement origin; separate groups with semicolons."))
conf.registerGlobalValue(DuckMarsh,"ignoreNicks",registry.String("ChanServ,NickServ,OperServ,HostServ,Global,PyLink,Relay,RelayBot","Service/relay bot nicknames excluded from interaction."))
