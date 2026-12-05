import datetime
import tempfile
import unittest
from pathlib import Path
from client import (OpenRouter, Service, AIError, AccessDenied, Limited,
                    key_from_file, validate_model, irc_lines, scope, relayed,
                    generation_prompt, system_prompt, OLD_PERSONALITY, clean_answer,
                    length_settings, addressed_prompt, trim_context, DEFAULT_PERSONALITY)

def response(text="Hello!", model="test/model:free", cost=0):
    return {"choices": [{"message": {"content": text, "reasoning": "not displayed"}}],
            "model": model, "usage": {"total_tokens": 76, "cost": cost}}

class TestClient(unittest.TestCase):
    def test_preset_and_price_cap(self):
        seen = []
        c = OpenRouter("unused", lambda p, d: (seen.append((p,d)), response())[1])
        result = c.chat("@preset/example-free", [{"role":"user", "content":"Hi"}])
        self.assertEqual(result, {"text":"Hello!", "model":"test/model:free", "tokens":76,"cost":0})
        path, data = seen[0]
        self.assertEqual(path, "/chat/completions")
        self.assertEqual(data["model"], "@preset/example-free")
        self.assertEqual(data["provider"]["max_price"], {"prompt":0, "completion":0, "request":0, "image":0})
        self.assertEqual(data["tool_choice"], "none")
        self.assertFalse(data["stream"])

    def test_model_allowlist(self):
        for model in ("@preset/example-free", "openrouter/free", "test/model:free"):
            self.assertEqual(validate_model(model), model)
        for model in ("test/paid-model", "https://example.com", "", "@preset/a/b"):
            with self.assertRaises(AIError):
                validate_model(model)

    def test_charge_pauses(self):
        c = OpenRouter("unused", lambda *_: response(cost=0.001))
        with self.assertRaises(AccessDenied):
            c.chat("openrouter/free", [])

    def test_empty_or_error(self):
        for data in ({"error":{"message":"ignored"}}, [], {}, response(text="")):
            c = OpenRouter("unused", lambda *_: data)
            with self.assertRaises(AIError):
                c.chat("openrouter/free", [])

    def test_info_no_sensitive_fields(self):
        c = OpenRouter("unused", lambda p: {"data": {"label":"secret-label", "free_model_daily_requests":{"used":1,"limit":50,"remaining":49}}})
        self.assertEqual(c.info(), {"used":1,"limit":50,"remaining":49})

    def test_info_missing_quota(self):
        c = OpenRouter("unused", lambda p: {"data": {}})
        self.assertEqual(c.info(), {"used":None,"limit":None,"remaining":None})

    def test_key_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"key"
            p.write_text("test-secret\n")
            p.chmod(0o644)
            with self.assertRaises(AIError):
                key_from_file(p)
            p.chmod(0o600)
            self.assertEqual(key_from_file(p),"test-secret")
            p.write_text("two words")
            with self.assertRaises(AIError):
                key_from_file(p)

    def test_irc_sanitize_and_split(self):
        lines=irc_lines("hi\x03 red\r\n"+"世界 "*1000)
        self.assertLessEqual(len(lines),12)
        self.assertTrue(all(len(line.encode()) <= 240 for line in lines))
        self.assertTrue(all("\x03" not in line and "\n" not in line for line in lines))
        self.assertTrue(lines[-1].endswith("..."))

    def test_long_word(self):
        lines=irc_lines("x"*2000)
        self.assertEqual(len(lines),9)
        self.assertTrue(all(len(line.encode())<=240 for line in lines))

    def test_multiline_factual_answer(self):
        answer = "\n".join("Point %d: substantive information." % i for i in range(1, 11))
        c = OpenRouter("unused", lambda *_: response(text=answer))
        self.assertEqual(c.chat("openrouter/free", [])["text"], answer)
        self.assertEqual(len(irc_lines(answer)), 10)

    def test_line_limit_and_command_protection(self):
        answer = "\n".join("Line %d" % i for i in range(20))
        self.assertEqual(len(irc_lines(answer)), 12)
        self.assertTrue(irc_lines(answer)[-1].endswith("..."))
        lines = irc_lines("!" + "x"*500)
        self.assertTrue(lines[0].startswith("> !"))
        self.assertEqual("".join(lines).replace("> ", "", 1), "!"+"x"*500)

    def test_generation_prompt(self):
        self.assertEqual(generation_prompt("what", "is BGP", "what is BGP"), ("what is BGP", True))
        self.assertEqual(generation_prompt("chat", "Hello", "chat Hello"), ("Hello", True))
        self.assertEqual(generation_prompt("once", "Hello", "once Hello"), ("Hello", False))
        self.assertTrue(generation_prompt("explain","IPv6","explain IPv6")[1])
        with self.assertRaises(AIError):
            generation_prompt("once","","once")

    def test_old_personality_migration(self):
        p = system_prompt(OLD_PERSONALITY)
        self.assertNotIn("four short sentences", p)
        self.assertIn("10 to 12", p)
        self.assertIn("Custom personality", system_prompt("Custom personality"))

    def test_completion_limit(self):
        seen=[]
        c=OpenRouter("unused",lambda p,d:(seen.append(d),response())[1])
        c.chat("openrouter/free", [])
        self.assertEqual(seen[-1]["max_completion_tokens"],2048)
        c.chat("openrouter/free", [], 99999)
        self.assertEqual(seen[-1]["max_completion_tokens"],4096)

    def test_completion_truncated(self):
        row = response("Partial answer")
        row["choices"][0]["finish_reason"] = "length"
        c = OpenRouter("unused", lambda *_: row)
        self.assertEqual(c.chat("openrouter/free", [])["text"], "Partial answer...")

    def test_length_modes(self):
        self.assertEqual(length_settings("short",12,2048),(3,512))
        self.assertEqual(length_settings("normal",12,2048),(7,1024))
        self.assertEqual(length_settings("detailed",12,2048),(12,2048))
        self.assertIn("1 to 3",system_prompt("Assistant",3,"short"))
        self.assertIn("4 to 7",system_prompt("Assistant",7,"normal"))
        self.assertIn("technical",DEFAULT_PERSONALITY)
        with self.assertRaises(AIError):
            length_settings("invalid",12,2048)

    def test_addressed_only(self):
        self.assertEqual(addressed_prompt("ExampleBot: How are you?", "ExampleBot"), "How are you?")
        self.assertEqual(addressed_prompt("ExampleBot, Tell me about BGP", "ExampleBot"), "Tell me about BGP")
        for message in ("hey ExampleBot, hello", "!ai hello", "ExampleBot: !op other", "ExampleBotOther: hello", "ExampleBot:", "ExampleBot:hello", "ExampleBot: /msg foo"):
            self.assertIsNone(addressed_prompt(message,"ExampleBot"))

    def test_context_budget(self):
        messages=[]
        for i in range(25):
            messages.extend([{"role":"user","content":str(i)+"x"*1000},{"role":"assistant","content":"y"*1000}])
        context=trim_context(messages,15,20000)
        self.assertLessEqual(sum(len(m["content"].encode()) for m in context),20000)
        self.assertEqual(len(context)%2,0)
        self.assertEqual(context[-2],messages[-2])
        self.assertEqual(len(trim_context(messages,15,100000)),30)

    def test_free_model_catalog(self):
        def row(id, p="0", c="0", modalities=None):
            return {"id":id,"pricing":{"prompt":p,"completion":c},"architecture":{"output_modalities":modalities or ["text"]}}
        data=[row("vendor/chat:free"),row("vendor/paid:free","0.1"),row("vendor/nonfree"),
              row("vendor/image:free",modalities=["image"]),row("vendor/chat:free"),
              {"id":"vendor/incomplete:free","architecture":{"output_modalities":None}}]
        c=OpenRouter("unused",lambda p:{"data":data})
        self.assertEqual(c.models(),["vendor/chat:free"])

    def test_scope(self):
        a=scope("network-a","#chat","nick!user@host",False)
        self.assertNotEqual(a,scope("network-b","#chat","nick!user@host",False))
        self.assertNotEqual(a,scope("network-a","#chat","nick!user@host",True))
        self.assertNotEqual(a,scope("network-a","#chat","nick2!user@host",False))
        self.assertNotEqual(a,scope("network-a","#help","nick!user@host",False))

    def test_relay(self):
        config=("#chat","network-a","RelayBot","network-b","|network-a")
        self.assertTrue(relayed("#chat","network-a","RelayBot",*config))
        self.assertTrue(relayed("#chat","network-b","nick|network-a",*config))
        self.assertFalse(relayed("#chat","network-a","nick",*config))
        self.assertFalse(relayed("#help","network-a","RelayBot",*config))

class TestService(unittest.TestCase):
    def setUp(self):
        self.now=[0]
        self.date=[datetime.date(2026,12,4)]
        self.s=Service(clock=lambda:self.now[0],day=lambda:self.date[0])
        self.requests=[]
        self.client=OpenRouter("unused", lambda p,d: (self.requests.append(d),response())[1])
        self.identity=scope("network-a","#chat","nick!user@host",False)

    def gen(self, text="Hi", remember=False, identity=None, daily=40):
        return self.s.generate(self.client,identity or self.identity,"@preset/example-free","Assistant",text,remember=remember,daily=daily)

    def test_one_shot_no_memory(self):
        self.gen()
        self.now[0]=16
        self.gen()
        self.assertEqual(len(self.requests[-1]["messages"]),2)

    def test_chat_context(self):
        self.gen("first",True)
        self.now[0]=16
        self.gen("second",True)
        self.assertEqual([m["content"] for m in self.requests[-1]["messages"]][1:],["first","Hello!","second"])
        self.assertIn("10 to 12", self.requests[-1]["messages"][0]["content"])

    def test_privacy_and_reset(self):
        self.gen("first",True)
        self.now[0]=16
        other=scope("network-a","#chat","nick!user@host",True)
        self.gen("private",True,other)
        self.assertEqual(len(self.requests[-1]["messages"]),2)
        self.s.reset(self.identity)
        self.now[0]=32
        self.gen("new",True)
        self.assertEqual(len(self.requests[-1]["messages"]),2)

    def test_expire_and_bound(self):
        for i in range(15):
            self.now[0]=i*16
            self.gen(str(i),True)
        self.assertEqual(len(self.s.history[self.identity][1]),24)
        self.now[0]=2200
        self.gen("new",True)
        self.assertEqual(len(self.requests[-1]["messages"]),2)

    def test_cooldown_and_quota(self):
        self.gen(daily=2)
        with self.assertRaises(AIError):
            self.gen(daily=2)
        self.now[0]=16
        self.gen(daily=2)
        self.now[0]=32
        with self.assertRaises(AIError):
            self.gen(daily=2)
        self.date[0]+=datetime.timedelta(days=1)
        self.gen(daily=2)
        self.assertEqual(self.s.stats()[:3],(1,1,76))

    def test_memory_uses_displayed_lines(self):
        body = "\n".join("Detail %d" % i for i in range(1, 21))
        self.client = OpenRouter("unused", lambda p,d: (self.requests.append(d), response(body))[1])
        first = self.gen("first", True)
        self.assertEqual(len(first["lines"]), 12)
        self.now[0]=16
        self.gen("continue", True)
        self.assertEqual(self.requests[-1]["messages"][-2]["content"], "\n".join(first["lines"]))

    def test_default_preferences_scoped(self):
        second=scope("network-a","#other","nick!user@host",False)
        self.assertIsNone(self.s.preference(self.identity,"length"))
        self.s.preference(self.identity,"length","short")
        self.assertEqual(self.s.preference(self.identity,"length"),"short")
        self.assertIsNone(self.s.preference(second,"length"))
        self.s.preference(self.identity,"length","default")
        self.assertIsNone(self.s.preference(self.identity,"length"))

    def test_model_catalog_cache(self):
        calls=[]
        c=OpenRouter("unused",lambda p:(calls.append(p),{"data":[]})[1])
        self.s.models(c);self.s.models(c)
        self.assertEqual(calls,["/models"])
        self.now[0]=301
        self.s.models(c)
        self.assertEqual(len(calls),2)

    def test_short_limits_applied(self):
        c=OpenRouter("unused",lambda p,d:(self.requests.append(d),response("\n".join(str(i) for i in range(15))))[1])
        result=self.s.generate(c,self.identity,"@preset/example-free","Assistant","Explain this",length="short")
        self.assertEqual(len(result["lines"]),3)
        self.assertEqual(self.requests[-1]["max_completion_tokens"],512)

    def test_status_cache(self):
        calls=[]
        c=OpenRouter("unused",lambda p:(calls.append(p),{"data":{}})[1])
        self.s.info(c); self.s.info(c)
        self.assertEqual(calls,["/key"])
        self.now[0]=61
        self.s.info(c)
        self.assertEqual(len(calls),2)

    def test_provider_rate_limit(self):
        def fail(*_): raise Limited("Rate limited",60)
        self.client=OpenRouter("unused",fail)
        with self.assertRaises(Limited):
            self.gen()
        self.now[0]=16
        with self.assertRaisesRegex(AIError,"cooling down"):
            self.gen()
        self.assertEqual(self.s.stats()[0],1)

    def test_access_denied(self):
        def fail(*_): raise AccessDenied("denied")
        self.client=OpenRouter("unused",fail)
        with self.assertRaises(AccessDenied):
            self.gen()
        self.now[0]=16
        with self.assertRaisesRegex(AIError,"paused"):
            self.gen()
        self.assertTrue(self.s.stats()[4])

    def test_busy(self):
        with self.s.lock, self.assertRaises(AIError):
            self.gen()

if __name__=="__main__":
    unittest.main()
