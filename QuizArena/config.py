from supybot import conf, registry

def configure(advanced):
    conf.registerPlugin("QuizArena", True)

QuizArena = conf.registerPlugin("QuizArena")
conf.registerChannelValue(QuizArena,"enabled",registry.Boolean(True,"Allow games and direct answers in this channel."))
conf.registerChannelValue(QuizArena,"rounds",registry.PositiveInteger(10,"Default questions per game, 1-25."))
conf.registerChannelValue(QuizArena,"questionSeconds",registry.PositiveInteger(45,"Question deadline in seconds, 15-120."))
conf.registerChannelValue(QuizArena,"lobbySeconds",registry.PositiveInteger(30,"Time to join a new game, 5-60 seconds."))
conf.registerChannelValue(QuizArena,"breakSeconds",registry.PositiveInteger(10,"Time between questions, 3-30 seconds."))
conf.registerChannelValue(QuizArena,"autoHints",registry.Boolean(True,"Reveal two hints at one-third and two-thirds of the round."))
conf.registerChannelValue(QuizArena,"manualHints",registry.Boolean(True,"Let players request hints with a short delay between them."))
conf.registerChannelValue(QuizArena,"speedBonus",registry.Boolean(False,"Award a ten-percent bonus for correct answers in the first third of a round."))
conf.registerChannelValue(QuizArena,"streakBonus",registry.Boolean(False,"Award a 50-point bonus on every third consecutive correct round."))
conf.registerChannelValue(QuizArena,"publicStart",registry.Boolean(True,"Allow any channel user to start a game. If false, only channel operators or owners may start."))
conf.registerGlobalValue(QuizArena,"color",registry.Boolean(True,"Use IRC bold and color formatting."))
conf.registerGlobalValue(QuizArena,"relayGroups",registry.String("","Explicit groups of linked network:#channel endpoints; first is the sole announcement origin. Separate endpoints with commas and groups with semicolons."))
conf.registerGlobalValue(QuizArena,"ignoreNicks",registry.String("RelayBot,Relay,ChanServ,NickServ,OperServ,HostServ,Global,PyLink","Service and relay bot nicknames that cannot answer questions or start games."))

conf.registerChannelValue(QuizArena,"autoDaily",registry.Boolean(False,"Opt in to a scheduled daily challenge on this channel; disabled by default."))
conf.registerChannelValue(QuizArena,"dailyTime",registry.String("14:00","Scheduled daily challenge time in UTC (HH:MM)."))
