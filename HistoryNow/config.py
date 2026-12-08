from supybot import conf

def configure(advanced):
    conf.registerPlugin("HistoryNow", True)

HistoryNow = conf.registerPlugin("HistoryNow")
