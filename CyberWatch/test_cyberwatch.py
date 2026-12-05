"""Offline provider, pagination, and persistent alert tests."""
import sys,types,unittest,json,tempfile
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from unittest.mock import patch
pkg=types.ModuleType("CyberWatch");pkg.__path__=[str(Path(__file__).parent)];sys.modules["CyberWatch"]=pkg
supybot=types.ModuleType("supybot")
class Plugin:
    def __init__(self,irc):pass
    def die(self):pass
supybot.callbacks=types.SimpleNamespace(Plugin=Plugin)
supybot.conf=types.SimpleNamespace()
supybot.ircdb=types.SimpleNamespace(checkCapability=lambda prefix,cap:prefix=="owner!x@y")
supybot.ircutils=types.SimpleNamespace(bold=lambda x:x,mircColor=lambda x,c:x)
supybot.ircmsgs=types.SimpleNamespace(notice=lambda nick,line:(nick,line),privmsg=lambda channel,line:(channel,line))
supybot.world=types.SimpleNamespace(ircs=[])
sys.modules["supybot"]=supybot
cmds=types.ModuleType("supybot.commands");cmds.wrap=lambda fn,opts:fn;cmds.optional=lambda *a:a
sys.modules["supybot.commands"]=cmds
from CyberWatch.client import *
from CyberWatch.alerts import *
from CyberWatch.plugin import CyberWatch,page_rows,debian_state

ID="CVE-2021-44228"
NVD_ROW={"cve":{"id":ID,"published":"2021-12-10T10:15:00","lastModified":"2026-12-04T12:00:00","vulnStatus":"Analyzed","descriptions":[{"lang":"en","value":"Apache Log4j vulnerability"}],"metrics":{"cvssMetricV31":[{"type":"Primary","source":"nvd@nist.gov","cvssData":{"baseScore":10,"baseSeverity":"CRITICAL"}}]},"references":[{"url":"https://logging.apache.org/security.html","tags":["Vendor Advisory"]},{"url":"https://example.com/exploit","tags":["Exploit"]}]}}
CVE_ROW={"cveMetadata":{"cveId":ID,"state":"PUBLISHED","datePublished":"2021-12-10","assignerShortName":"apache"},"containers":{"cna":{"title":"Apache Log4j","descriptions":[{"lang":"en","value":"Apache Log4j vulnerability"}],"metrics":[{"cvssV3_1":{"baseScore":10,"baseSeverity":"CRITICAL"}}]}}}
CAT={"vulnerabilities":[{"cveID":ID,"vendorProject":"Apache","product":"Log4j","dateAdded":"2021-12-10","dueDate":"2021-12-24","requiredAction":"Apply vendor patch","knownRansomwareCampaignUse":"Known"}]}
EP={"status":"OK","data":[{"cve":ID,"epss":"0.99","percentile":"0.999","date":"2026-12-04","time-series":[{"epss":"0.5","percentile":"0.9","date":"2026-12-03"}]}]}
DSA_TEXT="[05 Dec 2026] DSA-6684-1 ffmpeg - security update\n\t{CVE-2026-12345}\n\t[trixie] - ffmpeg 7:7.1.6-0+deb13u1\n[04 Dec 2026] DSA-6683-1 openssl - security update\n\t{CVE-2026-54321}\n\t[bookworm] - openssl 3.0.1\n"
TRACK={"log4j2":{ID:{"releases":{"trixie":{"status":"resolved","fixed_version":"2.17.1","urgency":"high"},"bookworm":{"status":"open","urgency":"high"},"sid":{"status":"resolved","fixed_version":"0"}}}}}
class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.clock=100;self.urls=[];self.fail_nvd=False
        def fetch(url,source,limit):
            self.urls.append(url)
            if source=="NVD":
                if self.fail_nvd:raise CyberError("NVD HTTP 503")
                data={"vulnerabilities":[NVD_ROW],"totalResults":1}
            elif source=="CVE Program":data=CVE_ROW
            elif source=="CISA KEV":data=CAT
            elif source=="FIRST EPSS":data=EP
            elif source=="Debian advisories":return DSA_TEXT.encode()
            elif source=="Debian tracker":data=TRACK
            return json.dumps(data).encode()
        self.c=Client(fetch=fetch,clock=lambda:self.clock,sleep=lambda v:setattr(self,"clock",self.clock+v))
    def test_nvd(self):
        r=self.c.lookup(ID);self.assertEqual(r["severity"],"CRITICAL");self.assertEqual(r["score"],10)
        self.assertEqual(r["refs"],["https://logging.apache.org/security.html"])
    def test_nvd_fallback(self):
        self.fail_nvd=True;self.assertEqual(self.c.lookup(ID)["source"],"CVE Program")
    def test_invalid_cve(self):
        with self.assertRaises(CyberError):self.c.lookup("../../../test")
        self.assertFalse(self.urls)
    def test_recent(self):
        self.assertEqual(len(self.c.recent(critical=True)),1)
        self.assertTrue(any("cvssV4Severity=CRITICAL" in x for x in self.urls))
        self.assertTrue(any("cvssV3Severity=CRITICAL" in x for x in self.urls))
        self.assertGreaterEqual(self.clock,106)
    def test_search(self):
        self.c.recent("nginx");self.assertIn("keywordSearch=nginx",self.urls[0])
    def test_cache(self):
        self.c.lookup(ID);self.c.lookup(ID);self.assertEqual(len(self.urls),1)
    def test_kev(self):self.assertEqual(self.c.kev()[0]["ransomware"],"Known")
    def test_epss(self):self.assertEqual(self.c.epss(ID)[0],("2026-12-04",.99,.999))
    def test_history(self):self.assertEqual(len(self.c.epss(ID,True)),2)
    def test_dsa(self):
        r=self.c.dsa()[0];self.assertEqual(r["releases"]["trixie"],"7:7.1.6-0+deb13u1");self.assertEqual(r["cves"],["CVE-2026-12345"])
    def test_tracker(self):
        r=self.c.tracker()["log4j2"][ID]
        self.assertEqual(debian_state(r["trixie"])[0],"FIXED")
        self.assertEqual(debian_state(r["bookworm"])[0],"VULNERABLE")
        self.assertEqual(debian_state(r["sid"])[0],"NOT AFFECTED")
        self.c.tracker();self.assertEqual(len(self.urls),1)
    def test_pagination(self):
        self.assertEqual(page_rows(list(range(12)),2)[0],[5,6,7,8,9])
        with self.assertRaises(CyberError):page_rows([],2)
    def test_invalid_data(self):
        c=Client(fetch=lambda *args:b'<html>')
        with self.assertRaises(CyberError):c.kev()
    def test_safe_text(self):self.assertEqual(clean("foo\x03bar\nhello"),"foo bar hello")

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"alerts.json";self.s=AlertStore(self.path)
        self.sent=[]
    def tearDown(self):self.tmp.cleanup()
    def test_default_disabled(self):self.assertEqual(self.s.targets(),[]);self.assertFalse(self.path.exists())
    def test_baseline_and_persistence(self):
        t=self.s.change("#Chat","network-a","on")
        self.assertEqual(self.s.apply_snapshot(t,"kev",[("A","old")],3,self.sent.append),0)
        self.assertEqual(self.s.apply_snapshot(t,"kev",[("B","new"),("A","old")],3,self.sent.append),1)
        self.assertEqual(self.sent,["new"])
        s=AlertStore(self.path);t=s.targets()[0]
        self.assertEqual(s.apply_snapshot(t,"kev",[("B","new"),("A","old")],3,self.sent.append),0)
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
    def test_single_origin(self):
        self.s.change("#chat","network-a","on")
        with self.assertRaises(CyberError):self.s.change("#CHAT","network-b","on")
        self.s.change("#chat","network-a","off");t=self.s.change("#chat","network-b","on")
        self.assertEqual(t["network"],"network-b")
    def test_disable_old_snapshot(self):
        t=self.s.change("#chat","network-a","on")
        self.s.change("#chat","network-a","off")
        self.assertEqual(self.s.apply_snapshot(t,"kev",[("A","new")],3,self.sent.append),0)
    def test_limit(self):
        t=self.s.change("#chat","network-a","on");self.s.apply_snapshot(t,"kev",[("A","old")],3,self.sent.append)
        rows=[(str(i),str(i)) for i in range(5)]
        self.assertEqual(self.s.apply_snapshot(t,"kev",rows,3,self.sent.append),3)
        self.assertEqual(self.s.apply_snapshot(t,"kev",rows,3,self.sent.append),2)
    def test_watch_reset(self):
        t=self.s.change("#chat","network-a","on")
        self.s.apply_snapshot(t,"critical",[("A","old")],3,self.sent.append)
        t=self.s.change("#chat","network-a","add","nginx")
        self.assertEqual(t["watch"],["nginx"]);self.assertNotIn("critical",t["seen"])
    def test_interval(self):
        with self.assertRaises(CyberError):self.s.change("#chat","network-a","interval",5)
        self.assertEqual(self.s.change("#chat","network-a","interval",30)["interval"],30)
    def test_corrupt(self):
        self.path.write_text("{bad");s=AlertStore(self.path)
        self.assertEqual(s.targets(),[])
        with self.assertRaises(CyberError):s.change("#chat","network-a","on")
        self.assertEqual(self.path.read_text(),"{bad")
    def test_watch_matching(self):
        self.assertTrue(watched({"description":"OpenSSL code flaw","record_title":""},["openssl"]))
        self.assertFalse(watched({"description":"notnginx","record_title":""},["nginx"]))

class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.bot=object.__new__(CyberWatch)
        self.bot._store=AlertStore(Path(self.tmp.name)/"alerts.json")
        test=ProviderTests();test.setUp();self.bot._client=lambda:test.c
        self.bot.registryValue=lambda *a:True
        self.bot.log=types.SimpleNamespace(warning=lambda *a:None)
        self.lines=[];self.notices=[]
        self.irc=types.SimpleNamespace(network="network-a",isChannel=lambda s:s.startswith("#"),reply=lambda s,**kw:self.lines.append(s),queueMsg=lambda s:self.notices.append(s))
        self.msg=types.SimpleNamespace(channel="#chat",nick="owner",prefix="owner!x@y")
    def tearDown(self):self.tmp.cleanup()
    def test_commands(self):
        for q,expected in [("","DSA"),("help","search"),("cve "+ID,"10.0"),("search nginx",ID),("latest",ID),("critical",ID),("kev","Apache"),("kev Apache","Apache"),("kev "+ID,"Ransomware"),("epss "+ID,"99.000%"),("history "+ID,"50.000%"),("references "+ID,"logging.apache.org"),("debian","ffmpeg"),("debian bookworm","openssl"),("debian log4j2","FIXED"),("debian "+ID,"VULNERABLE"),("status","NVD")]:
            with self.subTest(q=q):
                self.lines.clear();self.bot.cyber(self.irc,self.msg,[],q)
                self.assertIn(expected,"\n".join(self.lines))
                self.assertFalse(any("CyberWatch Error" in x for x in self.lines),self.lines)
    def test_notice(self):
        self.bot.cyber(self.irc,self.msg,[],"kev --notice")
        self.assertFalse(self.lines);self.assertTrue(self.notices)
    def test_owner(self):
        self.msg.prefix="stranger!x@y";self.bot.cyber(self.irc,self.msg,[],"alerts on")
        self.assertEqual(self.bot._store.targets(),[])
        self.assertIn("owner permission"," ".join(self.lines))
    def test_alert_controls(self):
        for q in ("watch add nginx","interval 30","alerts on","alerts status","watch list","alerts off"):
            self.bot.cyber(self.irc,self.msg,[],q)
        self.assertFalse(self.bot._store.targets());self.assertFalse(self.lines)
        self.assertIn("ENABLED",str(self.notices))

    def test_private_alerts(self):
        self.msg.channel=None;self.bot._joined=lambda target:self.irc
        for channel in ("#alerts","#ops"):
            self.bot.cyber(self.irc,self.msg,[],"alerts on "+channel)
            self.bot.cyber(self.irc,self.msg,[],"alerts status "+channel)
        self.assertEqual({v["channel"] for v in self.bot._store.targets()},{"#alerts","#ops"})
        self.assertFalse(self.lines);self.assertIn("ENABLED",str(self.notices))
        self.bot.cyber(self.irc,self.msg,[],"alerts off #alerts")
        self.assertEqual([v["channel"] for v in self.bot._store.targets()],["#ops"])

    def test_private_watch_interval(self):
        self.msg.channel=None
        for q in ("watch add linux kernel #chat","interval 45 #chat","watch list #chat"):
            self.bot.cyber(self.irc,self.msg,[],q)
        v=self.bot._store.status("#chat")
        self.assertEqual(v["watch"],["linux kernel"]);self.assertEqual(v["interval"],45)
        self.assertIn("linux kernel",str(self.notices))

    def test_private_requires_channel(self):
        self.msg.channel=None
        self.bot.cyber(self.irc,self.msg,[],"alerts on")
        self.assertIn("append #channel",str(self.notices))
        self.assertFalse(self.bot._store.targets())

    def test_private_requires_owner(self):
        self.msg.channel=None;self.msg.prefix="stranger!x@y"
        self.bot.cyber(self.irc,self.msg,[],"alerts on #chat")
        self.assertFalse(self.bot._store.targets())
        self.assertIn("owner permission",str(self.lines))

    def test_private_requires_joined(self):
        self.msg.channel=None;self.bot._joined=lambda target:None
        self.bot.cyber(self.irc,self.msg,[],"alerts on #chat")
        self.assertFalse(self.bot._store.targets())
        self.assertIn("not connected and joined",str(self.notices))

if __name__=="__main__":unittest.main()
