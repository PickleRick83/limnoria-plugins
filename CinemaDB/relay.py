"""Pure relay-origin matching; no IRC or network dependencies."""
import re

def parse_channels(value):
    return frozenset(x.casefold() for x in re.split(r"[\s,]+",value.strip()) if x)

def source_network(network, channel, nick, *, enabled, channels, relay_network, relay_nick, peer_network, peer_suffix):
    """Return the originating network of a possible relay copy, or None."""
    if not enabled or not all((relay_network,relay_nick,peer_network,peer_suffix)):
        return None
    a,b=relay_network.casefold(),peer_network.casefold()
    if a==b or not channel or not nick:
        return None
    channel=channel.casefold()
    if "*" not in channels and channel not in channels:
        return None
    n=network.casefold(); nick=nick.casefold()
    if n==a and nick==relay_nick.casefold():
        return peer_network
    if n==b and nick.endswith(peer_suffix.casefold()) and len(nick)>len(peer_suffix):
        return relay_network
    return None

def origin_present(connections, network, channel, current):
    """Require a live, joined local bot on the other network."""
    for peer in tuple(connections):
        if peer is current or peer.network.casefold()!=network.casefold():
            continue
        if not getattr(peer,"afterConnect",False) or getattr(peer,"zombie",False):
            continue
        # Limnoria's channel/user containers use IRC case mapping.
        try:
            state=peer.state.channels[channel]
            if peer.nick in state.users:
                return True
        except (KeyError, AttributeError, TypeError):
            continue
    return False
