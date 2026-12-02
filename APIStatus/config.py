from supybot import conf


def configure(advanced):
    conf.registerPlugin("APIStatus", True)


conf.registerPlugin("APIStatus")
