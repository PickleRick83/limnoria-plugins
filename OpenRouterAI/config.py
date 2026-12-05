from supybot import conf, registry
from .client import DEFAULT_PERSONALITY, DEFAULT_MODEL

def configure(advanced):
    conf.registerPlugin("OpenRouterAI", True)

OpenRouterAI = conf.registerPlugin("OpenRouterAI")
conf.registerGlobalValue(OpenRouterAI, "model", registry.String(DEFAULT_MODEL, "OpenRouter free model or preset."))
conf.registerGlobalValue(OpenRouterAI, "keyFile", registry.String("openrouter-api.key", "API key filename relative to the bot data directory, or absolute path."))
conf.registerGlobalValue(OpenRouterAI, "personality", registry.String(DEFAULT_PERSONALITY, "System message for conversational replies."))
conf.registerGlobalValue(OpenRouterAI, "dailyLimit", registry.Integer(40, "Maximum generation attempts per UTC day in this bot process."))
conf.registerGlobalValue(OpenRouterAI, "userCooldown", registry.Integer(15, "Seconds between generation attempts per requesting user."))
conf.registerGlobalValue(OpenRouterAI, "maxTokens", registry.Integer(2048, "Maximum completion tokens, including reasoning where applicable."))
conf.registerGlobalValue(OpenRouterAI, "maxLines", registry.Integer(12, "Maximum IRC lines per answer (4–15)."))
conf.registerGlobalValue(OpenRouterAI, "memoryTurns", registry.Integer(12, "Previous conversation turns (1–15, bounded by context bytes)."))
conf.registerChannelValue(OpenRouterAI, "defaultLength", registry.String("detailed", "Default answer length: short, normal or detailed."))
conf.registerChannelValue(OpenRouterAI, "addressedChat", registry.Boolean(False, "Chat when directly addressed by nickname in this channel."))
conf.registerChannelValue(OpenRouterAI, "enabled", registry.Boolean(True, "Enable AI generation in this channel."))
conf.registerGlobalValue(OpenRouterAI, "relayFilter", registry.Boolean(False, "Ignore commands echoed by the configured relay."))
conf.registerGlobalValue(OpenRouterAI, "relayChannel", registry.String("", "Relayed channel."))
conf.registerGlobalValue(OpenRouterAI, "relayNetwork", registry.String("", "Relay network."))
conf.registerGlobalValue(OpenRouterAI, "relayNick", registry.String("", "Relay nickname."))
conf.registerGlobalValue(OpenRouterAI, "peerNetwork", registry.String("", "Peer network."))
conf.registerGlobalValue(OpenRouterAI, "peerNickSuffix", registry.String("", "Relayed nickname suffix."))
