from supybot import conf, registry


def configure(advanced):
    conf.registerPlugin("SantaTracker", True)


SantaTracker = conf.registerPlugin("SantaTracker")

conf.registerGlobalValue(
    SantaTracker, "colors",
    registry.Boolean(True, "Enable red, green and gold IRC Christmas colors.")
)
