"""Shared relay groups use an explicitly designated single announcement origin."""
from .core import fold_irc, MarshError

def endpoint(network,channel):
    return network.casefold(),fold_irc(channel)

def route_key(ep):
    return ep[0]+":"+ep[1]

def parse_groups(text):
    routes={}
    if not text.strip():return routes
    for group in text.split(";"):
        if not group.strip():continue
        raw=[x.strip() for x in group.split(",")]
        if not 2<=len(raw)<=8:raise MarshError("Each relay group needs 2–8 network:#channel endpoints.")
        endpoints=[]
        for value in raw:
            network,sep,channel=value.partition(":")
            if not sep or not network or not channel or channel[0] not in "#&+!" or any(c.isspace() for c in value):
                raise MarshError("Use network:#channel for each relay endpoint.")
            endpoints.append(endpoint(network,channel))
        if len(set(endpoints))!=len(endpoints) or any(ep in routes for ep in endpoints):
            raise MarshError("An endpoint belongs to more than one relay group.")
        scope="shared:"+",".join(sorted(route_key(ep) for ep in endpoints))
        group_data=(scope,endpoints[0],frozenset(endpoints))
        for ep in endpoints:routes[ep]=group_data
    return routes
