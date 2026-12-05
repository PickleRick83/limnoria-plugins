import sys,types,unittest
from pathlib import Path
from rules import parse_channels, source_network, origin_present
pkg=types.ModuleType("RelayGuard");pkg.__path__=[str(Path(__file__).parent)];sys.modules["RelayGuard"]=pkg
supybot=types.ModuleType("supybot")
class Plugin:
    def __init__(self,irc):pass
    def registryValue(self,key):return self.settings[key]
supybot.callbacks=types.SimpleNamespace(Plugin=Plugin)
supybot.world=types.SimpleNamespace(ircs=[])
sys.modules["supybot"]=supybot
cmds=types.ModuleType("supybot.commands");cmds.wrap=lambda f,a:f;cmds.optional=lambda *a:a
sys.modules["supybot.commands"]=cmds
from RelayGuard.plugin import RelayGuard

class Tests(unittest.TestCase):
    def setUp(self):
        self.a=self.connection("network-a")
        self.b=self.connection("network-b")
        supybot.world.ircs=[self.a,self.b]
        self.guard=RelayGuard(self.a)
        self.guard.settings={"enabled":True,"channels":"#general,#Chat","relayNetwork":"network-a","relayNick":"RelayBot","peerNetwork":"network-b","peerNickSuffix":"|network-a"}
    def connection(self,network,joined=True):
        return types.SimpleNamespace(network=network,afterConnect=True,zombie=False,nick="ExampleBot",isChannel=lambda s:s.startswith("#"),state=types.SimpleNamespace(channels={k:types.SimpleNamespace(users={"ExampleBot"}) for k in ("#general","#chat","#Chat")} if joined else {}))
    def message(self,nick,channel="#chat",command="PRIVMSG",text="!ham help"):
        return types.SimpleNamespace(command=command,args=[channel,text],nick=nick)
    def test_both_directions(self):
        for channel in ("#general","#chat","#Chat"):
            for irc,nick in ((self.a,"RelayBot"),(self.b,"alice|network-a")):
                with self.subTest(channel=channel,network=irc.network):
                    self.assertIsNone(self.guard.inFilter(irc,self.message(nick,channel)))
    def test_local_preserved(self):
        for irc in (self.a,self.b):
            m=self.message("alice");self.assertIs(self.guard.inFilter(irc,m),m)
    def test_previews_and_natural_language(self):
        for text in ("www.google.com","flux, hello","just chatting","!ai hi"):
            self.assertIsNone(self.guard.inFilter(self.a,self.message("RelayBot",text=text)))
    def test_other_channel(self):
        m=self.message("RelayBot","#unlinked");self.assertIs(self.guard.inFilter(self.a,m),m)
    def test_other_network(self):
        m=self.message("RelayBot");self.assertIs(self.guard.inFilter(self.connection("other"),m),m)
    def test_private(self):
        m=self.message("RelayBot","ExampleBot");self.assertIs(self.guard.inFilter(self.a,m),m)
    def test_notice_events(self):
        for kind in ("NOTICE","JOIN","QUIT","MODE","PART","PING"):
            m=self.message("RelayBot",command=kind);self.assertIs(self.guard.inFilter(self.a,m),m)
    def test_disabled(self):
        self.guard.settings["enabled"]=False
        m=self.message("RelayBot");self.assertIs(self.guard.inFilter(self.a,m),m)
    def test_origin_absent(self):
        supybot.world.ircs=[self.a]
        m=self.message("RelayBot");self.assertIs(self.guard.inFilter(self.a,m),m)
        self.assertEqual(self.guard._passed,1)
    def test_origin_disconnected(self):
        self.b.afterConnect=False
        m=self.message("RelayBot");self.assertIs(self.guard.inFilter(self.a,m),m)
    def test_origin_parted(self):
        self.b.state.channels={}
        m=self.message("RelayBot");self.assertIs(self.guard.inFilter(self.a,m),m)
    def test_wrong_suffix(self):
        m=self.message("alice|other");self.assertIs(self.guard.inFilter(self.b,m),m)
    def test_invalid_settings(self):
        for setting,val in (("peerNickSuffix",""),("peerNetwork","network-a"),("relayNick","")):
            old=self.guard.settings[setting];self.guard.settings[setting]=val
            m=self.message("RelayBot");self.assertIs(self.guard.inFilter(self.a,m),m)
            self.guard.settings[setting]=old
    def test_wildcard_only_when_joined(self):
        self.guard.settings["channels"]="*"
        m=self.message("RelayBot","#another");self.assertIs(self.guard.inFilter(self.a,m),m)
        self.b.state.channels["#another"]=types.SimpleNamespace(users={"ExampleBot"})
        self.assertIsNone(self.guard.inFilter(self.a,m))
    def test_counter_and_status(self):
        self.guard.inFilter(self.a,self.message("RelayBot"))
        self.guard.inFilter(self.b,self.message("alice|network-a"))
        self.assertEqual(dict(self.guard._dropped),{"network-a":1,"network-b":1})
        out=[]
        irc=types.SimpleNamespace(reply=lambda text,**kw:out.append((text,kw)))
        self.guard.relayguard(irc,None,[],"status")
        self.assertTrue(all(kw.get("private") for _,kw in out))
        self.assertIn("Suppressed: 2",out[1][0])
        self.guard.relayguard(irc,None,[],"reset")
        self.assertFalse(self.guard._dropped)
    def test_parser(self):
        self.assertEqual(parse_channels(" #Chat, #general "),{"#chat","#general"})

if __name__=="__main__":unittest.main()
