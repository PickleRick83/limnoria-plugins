import time
from unittest.mock import patch
from supybot.test import ChannelPluginTestCase
from supybot import conf,ircmsgs,ircutils,ircdb
from .core import Encounter,SPECIES,Player,SHOP
from .plugin import Session
from .routes import endpoint,route_key

class DuckMarshTestCase(ChannelPluginTestCase):
    plugins=("DuckMarsh",)
    def setUp(self):
        super().setUp()
        conf.supybot.plugins.DuckMarsh.color.setValue(False)
        self.irc.afterConnect=True
        if self.irc.nick not in self.irc.state.channels[self.channel].users:
            self.irc.state.channels[self.channel].users.add(self.irc.nick)
        self.nick="Rick"
        self.prefix="Rick!user@host.domain.tld"
        self.irc.state.channels[self.channel].users.add(self.nick)
        self.cb=self.irc.getCallback("DuckMarsh")
        self.ep=endpoint(self.irc.network,self.channel)
        self.scope=route_key(self.ep)
        self.cb.setRegistryValue("enabled",False,self.channel,self.irc.network)
    def tearDown(self):
        self.cb.setRegistryValue("enabled",False,self.channel,self.irc.network)
        super().tearDown()
    def _clear(self):
        with self.cb._lock:self.cb._cool.clear()
        while self.irc.takeMsg():pass
    def _enable(self):
        self.cb.setRegistryValue("enabled",True,self.channel,self.irc.network)
        with self.cb._lock:
            self.cb._sessions[self.scope]=Session(self.scope,self.ep,time.monotonic()+100)
        return self.cb._sessions[self.scope]
    def testDisabled(self):
        self.assertRegexp("duck status","Disabled")
        with self.cb._lock:self.cb._sync(time.monotonic()+99999);self.assertFalse(self.cb._sessions)
    def testHelp(self):
        self.assertRegexp("duck help","start/stop/spawn")
        second=self.irc.takeMsg()
        if second is not None:
            self.assertIn("!bang",second.args[1])
    def testStartAutomaticStop(self):
        with patch.object(self.cb,"_admin",return_value=True):
            self.assertRegexp("duck start","Marsh opened")
            self.assertTrue(self.cb._enabled(self.ep))
            self._clear()
            with self.cb._lock:
                s=self.cb._sessions[self.scope]
                self.cb._sync(s.next_spawn)
                self.assertIsNotNone(s.active)
                self.assertGreater(s.active.expires,s.next_spawn)
                self.cb._tick(s,s.active.expires)
                self.assertIsNone(s.active)
                self.assertGreater(s.next_spawn,time.monotonic())
                self.cb._tick(s,s.next_spawn)
                self.assertIsNotNone(s.active)
            self._clear()
            self.assertRegexp("duck stop","Encounters disabled")
            self.assertFalse(self.cb._enabled(self.ep))
            self.assertNotIn(self.scope,self.cb._sessions)
    def testPublicNoStart(self):
        with patch.object(self.cb,"_admin",return_value=False):
            msg=self._feedMsg("duck start")
            self.assertEqual(msg.command,"NOTICE");self.assertIn("operator",msg.args[1])
    def testCatchSingleWinner(self):
        s=self._enable()
        with self.cb._lock:s.active=Encounter(SPECIES[0],"Clear skies",time.monotonic()+40)
        with patch.object(self.cb._rng,"randrange",side_effect=[99,0]):
            self.assertRegexp("bang","caught Pond duck")
        self.assertIsNone(s.active)
        p=self.cb._store.get(self.scope,self.irc.network.casefold()+":rick")
        self.assertEqual(p.hits,1)
        self._clear()
        response=self._feedMsg("bang")
        self.assertEqual(response.command,"NOTICE");self.assertIn("No active encounter",response.args[1])
    def testRescue(self):
        s=self._enable()
        with self.cb._lock:s.active=Encounter(SPECIES[6],"Clear skies",time.monotonic()+40)
        self.assertRegexp("rescue","rescued Stranded duckling")
        self.assertIsNone(s.active)
    def testNotice(self):
        msg=self._feedMsg("shop --notice")
        self.assertEqual(msg.command,"NOTICE")
        self.assertEqual(msg.args[0],self.nick)
    def testCooldown(self):
        self.assertRegexp("duck status","Disabled")
        while self.irc.takeMsg():pass
        self.irc.feedMsg(ircmsgs.privmsg(self.channel,"@shop",prefix=self.prefix))
        time.sleep(.15)
        self.assertIsNone(self.irc.takeMsg())
    def testColor(self):
        conf.supybot.plugins.DuckMarsh.color.setValue(True)
        try:
            from .plugin import COLORS
            for label in COLORS:
                text=self.cb._format(label,"test")[0]
                self.assertIn("\x03",text)
                self.assertEqual(ircutils.stripFormatting(text),f"DuckMarsh {label.upper()} | test")
        finally:conf.supybot.plugins.DuckMarsh.color.setValue(False)
    def testSharedRelay(self):
        from supybot.test import getTestIrc
        peer=getTestIrc("testnet2");peer.afterConnect=True
        peer.feedMsg(ircmsgs.join(self.channel,prefix=f"{peer.nick}!bot@local.test"))
        while peer.takeMsg():pass
        old=conf.supybot.plugins.DuckMarsh.relayGroups()
        conf.supybot.plugins.DuckMarsh.relayGroups.setValue(f"{self.irc.network}:{self.channel},testnet2:{self.channel}")
        try:
            scope,origin,_=self.cb._route(self.irc.network,self.channel)
            self.cb.setRegistryValue("enabled",True,self.channel,self.irc.network)
            with self.cb._lock:
                s=Session(scope,origin,time.monotonic()+100)
                s.active=Encounter(SPECIES[5],"Clear skies",time.monotonic()+40)
                self.cb._sessions[scope]=s
            peer.feedMsg(ircmsgs.privmsg(self.channel,"@photo",prefix="RelayBot!relay@host"))
            peer.feedMsg(ircmsgs.privmsg(self.channel,"@photo",prefix=f"Rick|{self.irc.network}!relay@host"))
            time.sleep(.15);self.assertIsNotNone(s.active)
            peer.feedMsg(ircmsgs.privmsg(self.channel,"@photo",prefix="Ben!user@host"))
            deadline=time.monotonic()+2
            while s.active is not None and time.monotonic()<deadline:time.sleep(.01)
            self.assertIsNone(s.active)
            row=self.cb._store.get(scope,"testnet2:ben")
            self.assertEqual(row.photos,1)
            response=self.irc.takeMsg()
            self.assertIsNotNone(response);self.assertIn("Ben@testnet2",response.args[1])
            self.assertIsNone(peer.takeMsg())
        finally:
            conf.supybot.plugins.DuckMarsh.relayGroups.setValue(old)


    def testStandaloneShop(self):
        self.assertRegexp("shop","Categories:")
        self._clear()
        self.assertRegexp("shop --notice","Categories:")

    def testStandaloneBuyAndRestock(self):
        self._enable()
        key=self.irc.network.casefold()+":rick"
        self.cb._store.save(self.scope,key,Player("Rick",coins=150,ammo=0,points=4000))
        self.assertRegexp("buy sights","equipped it")
        self.assertEqual(self.cb._store.get(self.scope,key).coins,50)
        self._clear()
        self.assertRegexp("reload","loaded 6 standard rounds")
        p=self.cb._store.get(self.scope,key)
        self.assertEqual(p.ammo,6)
        self.assertTrue(p.has("sights"))
        self.assertFalse(self.cb.isCommand("reload"))

    def testOldGameplayPrefixRejected(self):
        self._enable()
        response=self._feedMsg("duck shoot")
        self.assertEqual(response.command,"NOTICE")
        self.assertIn("standalone !bang",response.args[1])

    def testScopedReloadAndInventory(self):
        def msg(text,target=None):
            return ircmsgs.privmsg(target or self.channel,text,prefix=self.prefix)
        disabled=msg("@reload")
        self.assertIs(self.cb.inFilter(self.irc,disabled),disabled)
        self._enable()
        self.assertIn("DuckMarsh restock",self.cb.inFilter(self.irc,msg("@reload")).args[1])
        for text in ("@reload DuckMarsh","@config reload","@owner reload DuckMarsh"):
            raw=msg(text);self.assertIs(self.cb.inFilter(self.irc,raw),raw)
        raw=msg("@reload",self.irc.nick);self.assertIs(self.cb.inFilter(self.irc,raw),raw)
        self.assertRegexp("inventory","Loaded standard")
    def testLure(self):
        s=self._enable()
        key=self.irc.network.casefold()+":rick"
        self.cb._store.save(self.scope,key,Player("Rick",inventory={"bread":2}))
        self.assertRegexp("use bread","lure bonus")
        self.assertTrue(s.lure_used)
        self.assertEqual(self.cb._store.get(self.scope,key).inventory["bread"],1)
        self._clear()
        result=self._feedMsg("use bread")
        self.assertIn("already active",result.args[1])
    def testFlockContinues(self):
        s=self._enable()
        now=time.monotonic()
        with self.cb._lock:s.active=Encounter(SPECIES[0],"Clear",now+40,now,remaining=[SPECIES[1]])
        with patch.object(self.cb._rng,"randrange",side_effect=[99,0]):
            self.assertRegexp("bang","caught Pond duck")
        self.assertEqual(s.active.species,SPECIES[1])
    def testStandalonePhoto(self):
        s=self._enable()
        with self.cb._lock:s.active=Encounter(SPECIES[5],"Clear skies",time.monotonic()+40)
        self.assertRegexp("photo","photographed Sanctuary bird")
        self.assertIsNone(s.active)
    def testSpawnEscapeArtwork(self):
        s=self._enable()
        now=time.monotonic()
        with self.cb._lock:
            s.active=Encounter(SPECIES[0],"Clear",now+40,now)
            conf.supybot.plugins.DuckMarsh.color.setValue(True)
            self.cb._announce(s,40)
            self.cb._escape(s,now+40)
        first=self.irc.takeMsg()
        second=self.irc.takeMsg()
        self.assertEqual(ircutils.stripFormatting(first.args[1]),"¸.·°~°·.¸¸.·°~°·.¸ \\_(')> QUACK!")
        self.assertEqual(ircutils.stripFormatting(second.args[1]),"Pond duck flies away! °·.¸¸.·°~°·.¸¸.·°")
        self.assertIn("\x03",first.args[1])
        conf.supybot.plugins.DuckMarsh.color.setValue(False)
    def testAllShopCategories(self):
        for category in ("ammo","guns","gear","bait"):
            self._clear()
            first=self._feedMsg("shop "+category)
            messages=[first.args[1]]
            while (m:=self.irc.takeMsg()) is not None:messages.append(m.args[1])
            text=" ".join(messages)
            self.assertNotIn("Page",text)
            self.assertIn(category.upper(),text)
            for key,item in SHOP.items():
                if item.category==category:self.assertIn(key+":",text)
            self.assertTrue(all(len(m.encode("utf-8"))<=300 for m in messages))
    def testAllInventory(self):
        self._enable()
        key=self.irc.network.casefold()+":rick"
        p=Player("Rick",inventory={k:10 for k,v in SHOP.items() if v.kind!="gear"},owned=[k for k,v in SHOP.items() if v.kind=="gear"])
        self.cb._store.save(self.scope,key,p)
        first=self._feedMsg("inventory")
        messages=[first.args[1]]
        while (m:=self.irc.takeMsg()) is not None:messages.append(m.args[1])
        text=" ".join(messages)
        self.assertNotIn("Page",text)
        for k in SHOP:self.assertIn(k,text)
        self.assertTrue(all(len(m.encode("utf-8"))<=300 for m in messages))
    def testDailyAndBalance(self):
        self.assertRegexp("balance","Level 1.*Coins 50")
        self._clear()
        self.assertRegexp("duck daily","shoot: 0/5")


    def testMinimalSpecialCues(self):
        for species,suffix in ((SPECIES[3],"QUACK!"),(SPECIES[4],"..."),(SPECIES[5],"CHIRP!"),(SPECIES[6],"PEEP!")):
            art=self.cb._art(species)
            self.assertTrue(ircutils.stripFormatting(art).endswith(suffix))
            self.assertNotIn(species.name,art)
            self.assertNotIn("DuckMarsh",art)

    def testNewDefaults(self):
        for name,expected in (("spawnMin",600),("spawnMax",3600),("encounterSeconds",90)):
            self.assertEqual(self.cb.registryValue(name,self.channel,self.irc.network),expected)
        s=self._enable()
        now=time.monotonic()
        with self.cb._lock:
            self.cb._spawn(s,now)
            self.assertEqual(s.active.expires-now,90)
            self.cb._later(s,now)
            self.assertGreaterEqual(s.next_spawn-now,600)
            self.assertLessEqual(s.next_spawn-now,3600)
    def testSpeciesRevealOnlyWithBinoculars(self):
        s=self._enable()
        now=time.monotonic()
        with self.cb._lock:s.active=Encounter(SPECIES[7],"Foggy",now+90,now)
        first=self._feedMsg("duck status")
        self.assertIn("Duck in flight",first.args[1])
        self.assertNotIn("Moonveil",first.args[1])
        self._clear()
        key=self.irc.network.casefold()+":rick"
        self.cb._store.save(self.scope,key,Player("Rick",owned=["binoculars"],equipped={"field":"binoculars"}))
        self.assertRegexp("duck status","Moonveil")
