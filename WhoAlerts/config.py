from supybot import conf


def configure(advanced):
    conf.registerPlugin("WhoAlerts", True)


conf.registerPlugin("WhoAlerts")
