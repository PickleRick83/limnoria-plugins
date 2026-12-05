"""Offline provider, math and Limnoria adapter tests."""
import json
import math
import sys
import types
import unittest
from pathlib import Path
from client import Client, HamError, NOAA, grid, distance, antenna, phonetic, latest

class Tests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.requests=[]
        self.payloads={
            NOAA+"summary/10cm-flux.json":[{"flux":122,"time_tag":"2026-12-04T20:00:00"}],
            NOAA+"noaa-planetary-k-index.json":[{"Kp":2.0,"time_tag":"2026-12-05T06:00:00"}],
            NOAA+"summary/solar-wind-speed.json":[{"proton_speed":447,"time_tag":"2026-12-05T10:03:00Z"}],
            NOAA+"summary/solar-wind-mag-field.json":[{"bt":6,"bz_gsm":1,"time_tag":"2026-12-05T10:08:00Z"}],
            NOAA+"noaa-scales.json":{"0":{"DateStamp":"2026-12-05","TimeStamp":"09:53:00","G":{"Scale":"0"},"R":{"Scale":"0"},"S":{"Scale":"0"}},"1":{"DateStamp":"2026-12-05","R":{"MinorProb":"20","MajorProb":"5"},"G":{"Scale":"0"},"S":{"Prob":"1"}}},
            "https://www.hamqsl.com/solarxml.php":b'<solar><solardata><updated>05 Dec 2026 10:00 UTC</updated><calculatedconditions><band name="20m-30m" time="day">Good</band><band name="20m-30m" time="night">Fair</band></calculatedconditions></solardata></solar>',
            "https://callook.info/W1AW/json":{"status":"VALID","type":"CLUB","current":{"callsign":"W1AW","operClass":""},"otherInfo":{"expiryDate":"02/26/2031","frn":"secret"},"address":{"line1":"private"},"name":"private"},
            "https://callook.info/W0ZZZZ/json":{"status":"INVALID"},
        }
        def fetch(url):
            self.requests.append(url)
            x=self.payloads[url]
            if isinstance(x,Exception):raise x
            return x if isinstance(x,bytes) else json.dumps(x).encode()
        self.client=Client(fetch,lambda:self.now)

    def test_solar(self):self.assertIn("122 sfu",self.client.solar())
    def test_kp(self):self.assertIn("Kp: 2",self.client.kp())
    def test_wind(self):
        self.assertIn("447 km/s",self.client.wind()[0]);self.assertIn("Bz: 1 nT",self.client.wind()[1])
    def test_scales(self):self.assertIn("R0 radio blackout",self.client.scales()[0])
    def test_forecast(self):self.assertIn("20%",self.client.scales(True)[0])
    def test_bands(self):
        self.assertIn("Day: Good | Night: Fair",self.client.bands()[0][0])
        self.now+=3599;self.client.bands();self.assertEqual(len(self.requests),1)
        self.now+=1;self.client.bands();self.assertEqual(len(self.requests),2)
    def test_call(self):
        x=self.client.callsign("w1aw")
        self.assertIn("CLUB",x);self.assertIn("02/26/2031",x)
        self.assertNotIn("private",x)
        self.assertNotIn("private",str(self.client.cache))
        self.assertNotIn("secret",str(self.client.cache))
    def test_not_found(self):self.assertIn("Not found",self.client.callsign("W0ZZZZ"))
    def test_bad_call(self):
        with self.assertRaises(HamError):self.client.callsign("../W1AW")
        self.assertEqual(self.requests,[])
    def test_cache(self):
        self.client.solar();self.client.solar();self.assertEqual(len(self.requests),1)
        self.now+=901;self.client.solar();self.assertEqual(len(self.requests),2)
    def test_failure_cache(self):
        self.payloads[NOAA+"summary/10cm-flux.json"]=HamError("Unavailable")
        for _ in range(2):
            with self.assertRaises(HamError):self.client.solar()
        self.assertEqual(len(self.requests),1)
    def test_invalid_json(self):
        self.payloads[NOAA+"summary/10cm-flux.json"]=b'<html>'
        with self.assertRaises(HamError):self.client.solar()
    def test_bad_xml(self):
        self.payloads["https://www.hamqsl.com/solarxml.php"]=b'<!DOCTYPE x [<!ENTITY a "test">]><x>&a;</x>'
        with self.assertRaises(HamError):self.client.bands()
    def test_legacy_rows(self):
        self.assertEqual(latest([["time_tag","Kp"],["2026-12-01","4"],["2026-12-02","2"]],"Kp")["Kp"],"2")
    def test_null_latest(self):
        self.assertEqual(latest([{"time_tag":"2","flux":None},{"time_tag":"1","flux":123}],"flux")["flux"],123)
    def test_grid(self):
        self.assertEqual(grid("AA"),(-85,-170))
        self.assertEqual(grid("FN31"),(41.5,-73))
        self.assertEqual(grid("fn31pr"),grid("FN31PR"))
        self.assertTrue(41<grid("FN31PR")[0]<42)
        self.assertTrue(-73<grid("FN31PR00")[1]<-72)
    def test_invalid_grid(self):
        for x in ["ZZ","FN31ZZ","FN3","AA0000","FN31PRXX"]:
            with self.subTest(x=x), self.assertRaises(HamError):grid(x)
    def test_distance(self):
        km,b=distance("FN31","FN41");self.assertAlmostEqual(b,89.34,places=1);self.assertTrue(165<km<170)
        self.assertEqual(distance("FN31","FN31"),(0,None))
    def test_antenna(self):
        w,d,q=antenna("14.2");self.assertAlmostEqual(w,21.112145,places=5);self.assertAlmostEqual(d,32.9577,places=3);self.assertEqual(d,2*q)
    def test_invalid_freq(self):
        for f in ["0","-10","nan","inf","abc","9999999"]:
            with self.subTest(f=f),self.assertRaises(HamError):antenna(f)
    def test_phonetic(self):self.assertEqual(phonetic("W1AW"),"Whiskey 1 Alfa Whiskey")

# Minimal isolated adapter test; no configured IRC bot or Limnoria required.
pkg=types.ModuleType("HamRadio");pkg.__path__=[str(Path(__file__).parent)]
sys.modules["HamRadio"]=pkg
supybot=types.ModuleType("supybot")
class Plugin:
    def __init__(self,irc):pass
    def registryValue(self,k,channel=None):return self.settings.get(k,"")
supybot.callbacks=types.SimpleNamespace(Plugin=Plugin)
supybot.ircutils=types.SimpleNamespace(bold=lambda s:s,mircColor=lambda s,c:s)
supybot.ircmsgs=types.SimpleNamespace(notice=lambda nick,line:(nick,line))
sys.modules["supybot"]=supybot
cmds=types.ModuleType("supybot.commands");cmds.wrap=lambda fn,opts:fn;cmds.optional=lambda *a:a
sys.modules["supybot.commands"]=cmds
from HamRadio.plugin import HamRadio

class IRC:
    network="network-a"
    def __init__(self):self.lines=[];self.notices=[]
    def reply(self,line,**kw):self.lines.append(line)
    def queueMsg(self,msg):self.notices.append(msg)

class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.irc=IRC();self.plugin=HamRadio(self.irc)
        self.plugin.settings={"enabled":True,"relayFilter":False}
        self.msg=types.SimpleNamespace(nick="user",channel="#chat")
        sample=Tests();sample.setUp();self.plugin.client=sample.client

    def run_cmd(self,cmd):
        self.irc.lines.clear();self.irc.notices.clear()
        self.plugin.ham(self.irc,self.msg,[],cmd)
        return "\n".join(self.irc.lines)

    def test_all(self):
        cases={"":"HamRadio Solar","summary":"HamRadio Conditions","propagation":"SFI:","solar":"122 sfu","kp":"Kp: 2","wind":"447 km/s","blackout":"R0","forecast":"20%","bands":"Day: Good","call W1AW":"CLUB","callsign W1AW":"CLUB","status":"operational","grid FN31":"41.5000","distance FN31 FN41":"bearing","antenna 14.2":"Wavelength","phonetic W1AW":"Whiskey","qcode QTH":"Location","repeaters":"repeaterbook.com","help":"summary"}
        for command,expected in cases.items():
            with self.subTest(command=command):
                line=self.run_cmd(command)
                self.assertIn(expected,line)
                self.assertNotIn("HamRadio Error",line)
    def test_invalid(self):
        for cmd in ["foo","solar extra","call","grid ZZ","distance AA","antenna 0","qcode INVALID"]:
            with self.subTest(cmd=cmd):self.assertIn("HamRadio Error",self.run_cmd(cmd))
    def test_notice(self):
        self.assertEqual(self.run_cmd("antenna 14.2 --notice"),"")
        self.assertEqual(len(self.irc.notices),2)
        self.assertEqual(self.irc.notices[0][0],"user")
    def test_disabled(self):
        self.plugin.settings["enabled"]=False
        self.assertEqual(self.run_cmd("solar"),"")
    def test_relay(self):
        self.plugin.settings.update(relayFilter=True,relayChannel="#chat",relayNetwork="network-a",relayNick="RelayBot",peerNetwork="network-b",peerNickSuffix="|network-a")
        self.msg.nick="RelayBot";self.assertEqual(self.run_cmd("solar"),"")
        self.irc.network="network-b";self.msg.nick="user|network-a";self.assertEqual(self.run_cmd("solar"),"")
        self.msg.nick="user";self.assertIn("122",self.run_cmd("solar"))

if __name__=="__main__":unittest.main()
