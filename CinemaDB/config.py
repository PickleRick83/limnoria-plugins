from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin("CinemaDB", True)

CinemaDB = conf.registerPlugin("CinemaDB")
conf.registerChannelValue(CinemaDB, "enabled", registry.Boolean(True, "Enable CinemaDB in this channel."))
conf.registerChannelValue(CinemaDB, "color", registry.Boolean(True, "Use bold IRC colors in responses."))
conf.registerGlobalValue(CinemaDB, "keyFile", registry.String("cinema-omdb.key", "API key file, relative to the bot data directory or absolute."))
conf.registerGlobalValue(CinemaDB, "timeout", registry.PositiveInteger(10, "OMDb HTTP timeout in seconds (2-30)."))
conf.registerGlobalValue(CinemaDB, "messageDelay", registry.Float(2.0, "Seconds between reply lines (clamped to 0-5)."))
conf.registerGlobalValue(CinemaDB, "cooldown", registry.NonNegativeInteger(8, "Minimum seconds between commands by the same user and destination."))
conf.registerGlobalValue(CinemaDB, "dailyLimit", registry.PositiveInteger(950, "Process-local daily request cap, UTC; provider quota also applies."))
conf.registerGlobalValue(CinemaDB, "relayFilter", registry.Boolean(False, "Optional per-plugin relay-copy suppression; redundant when RelayGuard is configured."))
for name in ("relayChannels", "relayNetwork", "relayNick", "peerNetwork", "peerNickSuffix"):
    conf.registerGlobalValue(CinemaDB, name, registry.String("", "Set explicitly for matching shared IRC channels and network names."))
