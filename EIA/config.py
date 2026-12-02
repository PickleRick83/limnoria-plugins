from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin("EIA", True)

EIA = conf.registerPlugin("EIA")
conf.registerGlobalValue(EIA, "cacheSeconds", registry.Integer(900, "Seconds to cache EIA API results."))
