"""Limnoria command adapter."""
from pathlib import Path
import ipaddress
import threading
from supybot import callbacks, conf, ircmsgs, ircutils
from supybot.commands import wrap, optional
from .client import Client, LookupError, SELF_CHECK, protected, relayed, safe

class NetPrivacy(callbacks.Plugin):
    """Public IP network information and private email self-check resources."""
    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.Lock()
        self._client = Client()

    def _reply(self, irc, msg, notice, label, body):
        line = ircutils.bold(ircutils.mircColor("NetPrivacy " + label, "blue")) + " | " + body
        if notice:
            irc.queueMsg(ircmsgs.notice(msg.nick, line))
        else:
            irc.reply(line, prefixNick=False)

    def _flag(self, value, warning=True):
        if value is None:
            return ircutils.bold(ircutils.mircColor("UNKNOWN", "orange"))
        return ircutils.bold(ircutils.mircColor("YES" if value else "NO", "orange" if value and warning else "green" if not value else "blue"))

    def netpriv(self, irc, msg, args, query):
        """[help|status|ip ADDRESS|domain NAME|dns NAME TYPE|email] [--notice]

        Public network metadata, or a private email self-check link.
        """
        if self.registryValue("relayFilter") and relayed(
                msg.channel, irc.network, msg.nick,
                *[self.registryValue(k) for k in ("relayChannel", "relayNetwork", "relayNick", "peerNetwork", "peerNickSuffix")]):
            return
        words = (query or "").split()
        notice = "--notice" in words
        if notice:
            words.remove("--notice")
        command = words.pop(0).casefold() if words else "help"
        def out(label, body):
            self._reply(irc, msg, notice or command == "email", label, body)
        try:
            if command == "help" and not words:
                out("Help", "ip ADDRESS | domain NAME | dns NAME TYPE | status | email (private self-check link) | optional --notice")
                out("Help", "DNS types: A, AAAA, MX, NS, TXT, CNAME, CAA, SOA")
                return
            if command == "email":
                # Do not echo an address or submit it to any service.
                out("Email", "Check your own email privately: " + SELF_CHECK + " | Do not post email addresses in IRC.")
                return
            counts = {"ip": 1, "status": 0, "domain": 1, "dns": 2}
            if command not in counts or len(words) != counts[command]:
                raise LookupError("Usage: netpriv ip ADDRESS | domain NAME | dns NAME TYPE | status | email [--notice].")
            deny = protected(Path(conf.supybot.directories.data()) / "netprivacy-protected.txt")
            with self._lock:
                self._client.ttl = max(0, min(3600, self.registryValue("cacheSeconds")))
                client = self._client
            if command in ("domain", "dns"):
                kinds = ("A", "AAAA") if command == "domain" else (words[1].upper(),)
                name, results = client.dns(words[0], kinds, deny)
                for kind in kinds:
                    result = results[kind]
                    prefix = ircutils.bold(safe(name, 110)) + " | " + kind + " | "
                    if result is None:
                        out("DNS", prefix + ircutils.mircColor("Temporarily unavailable", "orange"))
                        continue
                    if result["status"] == 3:
                        out("DNS", prefix + "Name does not exist (NXDOMAIN)")
                        continue
                    records = result["records"]
                    if not records:
                        out("DNS", prefix + "No matching public records")
                        continue
                    for value, ttl in records[:5]:
                        out("DNS", prefix + safe(value, 170) + " | TTL: " + (str(ttl) + "s" if ttl is not None else "Unavailable"))
                    if len(records) > 5:
                        out("DNS", prefix + "Showing first 5 of " + str(len(records)) + " records")
                return
            d = client.lookup(words[0] if command == "ip" else "8.8.8.8", deny, fresh=command == "status")
            if command == "status":
                out("API", ircutils.bold(ircutils.mircColor("Operational", "green")) + " | HackMyIP")
                return
            loc, net, flags = d["location"], d["network"], d["privacy"]
            out("IP", ircutils.bold(d["ip"]) + " | IPv%d | Approximate provider data" % ipaddress.ip_address(d["ip"]).version)
            country = loc["country_name"] + " (" + loc["country"] + ")"
            if "city" in loc:
                out("Location", country + " | " + loc["city"] + ", " + loc["region"] + " | ZIP: " + loc["postal_code"])
                out("Geolocation", "Lat: " + loc["latitude"] + " | Lon: " + loc["longitude"] + " | Timezone: " + loc["timezone"])
            else:
                out("Location", country + " | Region: " + loc["region"])
            asn = net["asn"]
            if asn.isdecimal():
                asn = "AS" + asn
            out("Network", "ASN: " + asn + " | ISP: " + net["isp"] + " | Org: " + net["org"])
            out("Classification", "Hosting: " + self._flag(flags["hosting"]) + " | Proxy: " + self._flag(flags["proxy"]) + " | Mobile: " + self._flag(flags["mobile"], False))
        except LookupError as exc:
            out("Error", ircutils.bold(ircutils.mircColor(str(exc), "red")))

    netpriv = wrap(netpriv, [optional("text", "")])

Class = NetPrivacy
