from supybot import conf, registry


def configure(advanced):
    conf.registerPlugin("PhoneLookup", True)


PhoneLookup = conf.registerPlugin("PhoneLookup")
conf.registerGlobalValue(
    PhoneLookup, "keyFile",
    registry.String("", "Path to a local VeriRoute Intel API key file for U.S. current-carrier lookups.", private=True),
)
conf.registerGlobalValue(
    PhoneLookup, "numLookupKeyFile",
    registry.String("", "Path to a local NumLookup API key file for U.S. and international lookups.", private=True),
)
conf.registerChannelValue(
    PhoneLookup, "publicLive",
    registry.Boolean(False, "Let channel users request NumLookup results by IRC notice."),
    opSettable=False,
)
