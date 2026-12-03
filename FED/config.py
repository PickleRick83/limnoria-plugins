from supybot import conf,registry

def configure(advanced):
    conf.registerPlugin("FED",True)

FED=conf.registerPlugin("FED")
conf.registerGlobalValue(FED,"cacheSeconds",registry.Integer(900,"Seconds to cache Treasury data."))
