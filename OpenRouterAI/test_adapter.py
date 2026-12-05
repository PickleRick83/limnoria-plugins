"""Offline adapter tests with minimal Limnoria interface stubs."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch
import client

def load_adapter():
    root=Path(__file__).resolve().parent
    package=types.ModuleType("_openrouterai_test")
    package.__path__=[str(root)]
    supybot=types.ModuleType("supybot")
    commands=types.ModuleType("supybot.commands")
    commands.wrap=lambda fn,_:fn
    commands.optional=lambda *a:a
    supybot.callbacks=types.SimpleNamespace(Plugin=type("Plugin",(),{"__init__":lambda self,irc:None}), addressed=lambda irc,msg:msg.tagged("addressed") or client.addressed_prompt(msg.args[1],irc.nick))
    supybot.conf=types.SimpleNamespace(supybot=types.SimpleNamespace(directories=types.SimpleNamespace(data=lambda:"data")))
    supybot.ircmsgs=types.SimpleNamespace(notice=lambda nick,text:(nick,text))
    supybot.ircutils=types.SimpleNamespace(bold=lambda text:text,mircColor=lambda text,color:text)
    spec=importlib.util.spec_from_file_location("_openrouterai_test.plugin",root/"plugin.py")
    module=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"_openrouterai_test":package,"_openrouterai_test.client":client,
                                  "supybot":supybot,"supybot.commands":commands}):
        spec.loader.exec_module(module)
    return module.OpenRouterAI

class TestAdapter(unittest.TestCase):
    def setUp(self):
        self.replies=[]
        self.notices=[]
        self.suppressed=[]
        self.irc=types.SimpleNamespace(network="network-a",nick="ExampleBot",
            reply=lambda text,**kw:self.replies.append(text),
            queueMsg=lambda msg:self.notices.append(msg),
            noReply=lambda:self.suppressed.append(True))
        self.msg=types.SimpleNamespace(channel="#chat",nick="alice",prefix="alice!user@host",args=("#chat","ExampleBot: How are you?"),server_tags={},isError=False)
        self.tags={}
        self.msg.command="PRIVMSG"
        self.msg.tag=lambda key,value=True:self.tags.__setitem__(key,value)
        self.msg.tagged=lambda key:self.tags.get(key)
        self.plugin=load_adapter()(self.irc)
        self.cfg={"relayFilter":False,"enabled":True,"model":"openrouter/free",
             "keyFile":"openrouter-api.key","personality":"Assistant","dailyLimit":40,
             "userCooldown":15,"maxTokens":2048,"maxLines":12,"memoryTurns":12,"defaultLength":"detailed",
             "addressedChat":False,"relayChannel":"#chat","relayNetwork":"network-a","relayNick":"RelayBot","peerNetwork":"network-b","peerNickSuffix":"|network-a"}
        self.plugin.registryValue=lambda name,*_:self.cfg[name]
        self.calls=[]
        self.plugin.service.generate=lambda *args,**kwargs:(self.calls.append((args,kwargs)),
           {"lines":["First line","Second line"]})[1]
    def test_plain_output_and_memory(self):
        self.plugin.ai(self.irc,self.msg,[],"What is BGP?")
        self.assertEqual(self.replies,["First line","Second line"])
        self.assertTrue(self.calls[0][1]["remember"])
        self.assertEqual(self.calls[0][1]["max_lines"],12)
        self.assertEqual(self.calls[0][1]["max_tokens"],2048)
    def test_notice_and_stateless(self):
        self.plugin.ai(self.irc,self.msg,[],"once hello --notice")
        self.assertEqual(self.notices,[("alice","First line"),("alice","Second line")])
        self.assertFalse(self.calls[0][1]["remember"])
        self.assertFalse(self.replies)
    def test_direct_address_disabled(self):
        self.plugin.invalidCommand(self.irc,self.msg,["How","are","you?"])
        self.assertEqual(self.calls,[])
    def test_direct_address_enabled(self):
        self.cfg["addressedChat"]=True
        self.plugin.invalidCommand(self.irc,self.msg,["How","are","you?"])
        self.assertEqual(self.replies,["First line","Second line"])
        self.assertEqual(self.calls[0][0][4],"How are you?")
        self.assertTrue(self.calls[0][1]["remember"])
    def test_unrelated_messages_and_relay_ignored(self):
        self.cfg["addressedChat"]=True
        self.msg.args=("#chat","normal conversation")
        self.plugin.invalidCommand(self.irc,self.msg,["normal"])
        self.msg.args=("#chat","!foo something")
        self.plugin.invalidCommand(self.irc,self.msg,["foo"])
        self.msg.args=("#chat","ExampleBot: How are you?")
        self.cfg["relayFilter"]=True
        self.msg.nick="RelayBot"
        self.plugin.invalidCommand(self.irc,self.msg,["How"])
        self.assertEqual(self.calls,[])
    def test_relayed_direct_address_suppressed_even_when_disabled(self):
        self.cfg["relayFilter"] = True
        self.cfg["relayChannel"] = "#chat"
        self.cfg["addressedChat"] = False
        self.irc.network = "network-b"
        self.msg.nick = "alice|network-a"
        self.msg.prefix = "alice|network-a!user@host"
        self.msg.args = ("#chat", "ExampleBot, how are ya")
        self.plugin.invalidCommand(self.irc,self.msg,["how","are","ya"])
        self.assertEqual(self.suppressed,[True])
        self.assertEqual(self.calls,[])
        self.assertEqual(self.replies,[])
    def test_unrelated_relay_command_not_suppressed(self):
        self.irc.network = "network-b"
        self.msg.nick = "alice|network-a"
        self.msg.args = ("#chat", "!nonexistent")
        self.plugin.invalidCommand(self.irc,self.msg,["nonexistent"])
        self.assertEqual(self.suppressed,[])
        self.assertEqual(self.calls,[])
    def test_length_preference_and_override(self):
        self.plugin.ai(self.irc,self.msg,[],"length short")
        self.plugin.ai(self.irc,self.msg,[],"What is BGP?")
        self.assertEqual(self.calls[-1][1]["length"],"short")
        self.plugin.ai(self.irc,self.msg,[],"normal Tell me more")
        self.assertEqual(self.calls[-1][1]["length"],"normal")
    def test_model_select_free_and_default(self):
        self.plugin.service.models=lambda _:["vendor/model:free"]
        self.plugin.ai(self.irc,self.msg,[],"model vendor/model:free")
        self.plugin.ai(self.irc,self.msg,[],"Hello")
        self.assertEqual(self.calls[-1][0][2],"vendor/model:free")
        self.plugin.ai(self.irc,self.msg,[],"model default")
        self.plugin.ai(self.irc,self.msg,[],"Hello again")
        self.assertEqual(self.calls[-1][0][2],"openrouter/free")
    def test_model_reject_arbitrary_preset(self):
        self.plugin.service.models=lambda _:["vendor/model:free"]
        self.plugin.ai(self.irc,self.msg,[],"model @preset/unknown")
        self.assertIn("Error",self.replies[-1])
    def test_natural_question_pre_dispatch(self):
        self.cfg["addressedChat"] = True
        question = "ExampleBot, do you think Linux is a good operating system"
        self.msg.args = ("#chat", question)
        returned = self.plugin.inFilter(self.irc,self.msg)
        self.assertIs(returned,self.msg)
        self.assertEqual(self.msg.args[1],question)
        self.assertEqual(self.tags["addressed"],"openrouterai natural")
        self.plugin.natural(self.irc,self.msg,[])
        self.assertEqual(self.replies,["First line","Second line"])
        self.assertEqual(self.calls[0][0][4],"do you think Linux is a good operating system")
    def test_natural_relay_pre_dispatch_even_disabled(self):
        self.cfg.update(relayFilter=True,relayChannel="#chat",addressedChat=False)
        self.irc.network="network-b"
        self.msg.nick="alice|network-a"
        self.msg.prefix="alice|network-a!user@host"
        self.msg.args=("#chat","ExampleBot, do you think Linux is nice")
        self.plugin.inFilter(self.irc,self.msg)
        self.assertEqual(self.tags["addressed"],"openrouterai natural")
        self.plugin.natural(self.irc,self.msg,[])
        self.assertEqual(self.suppressed,[True])
        self.assertEqual(self.calls,[])
        self.assertEqual(self.replies,[])
    def test_explicit_commands_and_unrelated_untouched(self):
        self.cfg["addressedChat"]=True
        for line in ("!weather London","ExampleBot: weather London","ExampleBot: !list","ExampleBot: ai hello","ExampleBot: status","hey ExampleBot, do you like Linux?"):
            self.tags.clear()
            self.msg.args=("#chat",line)
            self.plugin.inFilter(self.irc,self.msg)
            self.assertNotIn("openrouteraiNatural",self.tags)
    def test_direct_address_off_and_internal_command_guard(self):
        self.msg.args=("#chat","ExampleBot: do you know Linux?")
        self.plugin.inFilter(self.irc,self.msg)
        self.assertFalse(self.tags)
        self.plugin.natural(self.irc,self.msg,[])
        self.assertEqual(self.suppressed,[True])
        self.assertEqual(self.calls,[])
    def test_question_with_brackets_not_interpolated(self):
        self.cfg["addressedChat"]=True
        self.msg.args=("#chat","ExampleBot: can you explain [example] syntax?")
        self.plugin.inFilter(self.irc,self.msg)
        self.assertEqual(self.tags["addressed"],"openrouterai natural")
        self.plugin.natural(self.irc,self.msg,[])
        self.assertEqual(self.calls[0][0][4],"can you explain [example] syntax?")
    def test_status_heading_kept(self):
        self.plugin.service.info=lambda _: {}
        self.plugin.ai(self.irc,self.msg,[],"status")
        self.assertEqual(self.replies,["OpenRouterAI API | Operational | OpenRouter | Key accepted"])

if __name__=="__main__":
    unittest.main()
