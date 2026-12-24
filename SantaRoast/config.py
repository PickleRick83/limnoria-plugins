from supybot import conf, registry


def configure(advanced):
    conf.registerPlugin("SantaRoast", True)


SantaRoast = conf.registerPlugin("SantaRoast")
conf.registerChannelValue(SantaRoast, "enabled",
    registry.Boolean(True, "Enable SantaRoast in this channel."))
conf.registerChannelValue(SantaRoast, "colors",
    registry.Boolean(True, "Use red, green and gold IRC Christmas colors."))
conf.registerGlobalValue(SantaRoast, "userCooldown",
    registry.NonNegativeInteger(15, "Seconds between roasts by the same nick on a network."))
conf.registerGlobalValue(SantaRoast, "targetCooldown",
    registry.NonNegativeInteger(45, "Seconds between roasts of the same nick on a network."))
conf.registerGlobalValue(SantaRoast, "channelCooldown",
    registry.NonNegativeInteger(5, "Seconds between any two roasts in the same channel."))
