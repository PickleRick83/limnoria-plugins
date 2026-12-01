from supybot import conf


def configure(advanced):
    conf.registerPlugin("DomainWhois", True)


conf.registerPlugin("DomainWhois")
