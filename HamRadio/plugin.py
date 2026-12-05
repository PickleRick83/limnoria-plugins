"""Amateur radio command interface."""
from supybot import callbacks, ircmsgs, ircutils
from supybot.commands import wrap, optional
from .client import Client, HamError, grid, distance, antenna, phonetic, Q_CODES
from .activity import spot_rows, psk, alerts
from .satellite import orbit_summary, predict, SATELLITES

class HamRadio(callbacks.Plugin):
    """Space weather, HF propagation, callsigns and radio calculators."""
    threaded=True

    def __init__(self,irc):
        super().__init__(irc)
        self.client=Client()

    def _relayed(self,irc,msg):
        if not self.registryValue("relayFilter"):
            return False
        channel,network,nick,peer,suffix=(self.registryValue(k).casefold() for k in ("relayChannel","relayNetwork","relayNick","peerNetwork","peerNickSuffix"))
        if not channel or (msg.channel or "").casefold()!=channel:
            return False
        net=irc.network.casefold()
        n=msg.nick.casefold()
        return bool((network and nick and net==network and n==nick) or (peer and suffix and net==peer and n.endswith(suffix)))

    def ham(self,irc,msg,args,query):
        """[command] [arguments] [--notice]

        Amateur radio tools. Use ham help for commands.
        """
        if self._relayed(irc,msg):
            return
        if not self.registryValue("enabled",msg.channel):
            return
        w=(query or "").split()
        notice="--notice" in w
        w=[x for x in w if x!="--notice"]
        cmd=w.pop(0).lower() if w else "summary"
        def out(label,body,color="blue"):
            line=ircutils.bold(ircutils.mircColor("HamRadio "+label,color))+" | "+body
            if notice:
                irc.queueMsg(ircmsgs.notice(msg.nick,line))
            else:
                irc.reply(line,prefixNick=False)
        def require(n,usage):
            if len(w)!=n:
                raise HamError("Usage: !ham "+usage)
        try:
            if cmd in ("help","list"):
                require(0,"help")
                out("Help","summary, solar, kp, wind, blackout, forecast, bands, call <callsign>, status")
                out("Activity","dx, pota, sota, spots, ft8, ft4 [band] [mode] [page] | psk <call> [mode] | alerts")
                out("Satellite","sat [name] | iss | passes <grid> [name] | contests | worldcall")
                out("Tools","grid <locator>, distance <grid1> <grid2>, antenna <MHz>, phonetic <text>, qcode <code>, repeaters | Append --notice")
            elif cmd in ("summary","propagation"):
                require(0,"summary")
                for label, fn in [("Solar",self.client.solar),("Kp",self.client.kp),("Conditions",lambda:self.client.scales()[0])]:
                    try:out(label,fn())
                    except HamError:out(label,"Temporarily unavailable","red")
            elif cmd in ("solar","kp"):
                require(0,cmd)
                out(cmd.capitalize(),getattr(self.client,cmd)())
            elif cmd=="wind":
                require(0,cmd)
                for line in self.client.wind():out("Wind",line)
            elif cmd in ("blackout","forecast"):
                require(0,cmd)
                for line in self.client.scales(cmd=="forecast"):out(cmd.capitalize(),line)
            elif cmd=="bands":
                require(0,cmd)
                lines,updated=self.client.bands()
                out("HF","Estimates, not guaranteed path conditions | "+updated+" | HAMQSL.com (N0NBH)")
                # Two estimates per IRC line.
                for i in range(0,len(lines),2):out("HF"," || ".join(lines[i:i+2]))
            elif cmd in ("call","callsign"):
                require(1,"call <U.S. callsign>")
                out("Callsign",self.client.callsign(w[0]))
            elif cmd=="status":
                require(0,cmd)
                self.client.solar()
                out("API","NOAA SWPC operational (solar data; may be cached)","green")
            elif cmd=="grid":
                require(1,"grid <locator>")
                lat,lon=grid(w[0])
                out("Grid",f"{w[0].upper()} | Grid center: {lat:.4f}°, {lon:.4f}°")
            elif cmd=="distance":
                require(2,"distance <grid1> <grid2>")
                km,bearing=distance(*w)
                direction=f"{bearing:.1f}° true" if bearing is not None else "undefined"
                out("Distance",f"{w[0].upper()} → {w[1].upper()} | {km:,.1f} km / {km/1.609344:,.1f} mi | Initial bearing: {direction} | Grid centers")
            elif cmd in ("antenna","wavelength"):
                require(1,"antenna <frequency MHz>")
                wave,dipole,quarter=antenna(w[0])
                out("Antenna",f"{float(w[0]):g} MHz | Wavelength: {wave:.3f} m | Half-wave dipole: {dipole:.3f} ft / {dipole*0.3048:.3f} m")
                out("Antenna",f"Quarter-wave element: {quarter:.3f} ft / {quarter*0.3048:.3f} m | Approximate wire lengths; trim and tune")
            elif cmd=="phonetic":
                out("Phonetic",phonetic(" ".join(w)))
            elif cmd=="qcode":
                require(1,"qcode <Q-code>")
                code=w[0].upper()
                if code not in Q_CODES:
                    raise HamError("Supported: "+", ".join(sorted(Q_CODES)))
                out("Q-code",code+" | "+Q_CODES[code])
            elif cmd in ("dx","pota","sota","spots","ft8","ft4"):
                for line in spot_rows(self.client,cmd,w):
                    out(cmd.upper(),line)
            elif cmd=="psk":
                if len(w) not in (1,2):raise HamError("Usage: !ham psk <callsign> [FT8|FT4|PSK31|JS8]")
                for line in psk(self.client,w[0],w[1] if len(w)==2 else "FT8"):
                    out("PSK",line)
            elif cmd=="alerts":
                require(0,cmd)
                for line in alerts(self.client):out("Alert",line)
            elif cmd=="sat":
                if not w:
                    out("Satellite","Supported: "+", ".join(SATELLITES)+" | !ham sat ISS | !ham passes FN31 ISS")
                else:
                    require(1,"sat <name>")
                    out("Orbit",orbit_summary(self.client,w[0]))
            elif cmd=="iss":
                require(0,cmd)
                for line in predict(self.client,"ISS"):out("ISS",line)
            elif cmd=="passes":
                if len(w) not in (1,2):raise HamError("Usage: !ham passes <grid> [satellite name]")
                for line in predict(self.client,w[1] if len(w)==2 else "ISS",w[0]):
                    out("Pass",line)
            elif cmd=="contests":
                require(0,cmd)
                out("Contests","WA7BNM Contest Calendar: https://www.contestcalendar.com/ | ARRL: https://www.arrl.org/contest-calendar")
            elif cmd=="worldcall":
                require(0,cmd)
                out("Callbooks","HamDB (AU, CA, CZ, DE, US): https://hamdb.org/ | International callbook: https://www.qrz.com/ | U.S. API: !ham call W1AW")
            elif cmd=="repeaters":
                require(0,cmd)
                out("Repeaters","Search amateur and GMRS repeaters at https://www.repeaterbook.com/ | Data courtesy of RepeaterBook.com (web directory)")
            else:
                raise HamError("Unknown command. Use !ham help.")
        except HamError as exc:
            out("Error",str(exc),"red")

    ham=wrap(ham,[optional("text","")])

Class=HamRadio
