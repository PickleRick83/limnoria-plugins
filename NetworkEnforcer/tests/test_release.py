"""Isolated tests with mocked Limnoria API, no IRC connections."""
import logging
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest

# Explicitly stub the Limnoria interfaces used in these offline tests.
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
class Node:
    def __init__(self,value=None):self.value=value
    def __call__(self):return self.value
    def __str__(self):return str(self.value)
    def get(self,name):return getattr(self,name)
class Plugin:
    def __init__(self,irc):self.log=logging.getLogger(type(self).__name__)
    def registryValue(self,key):return getattr(getattr(supybot.conf.supybot.plugins,type(self).__name__),key)()
    def die(self):pass
class IrcMsg:
    def __init__(self,command,args):self.command=command;self.args=args
    def __str__(self):return self.command+' '+' '.join(self.args)+'\r\n'
supybot=types.ModuleType('supybot')
conf=types.ModuleType('supybot.conf')
conf.supybot=Node();conf.supybot.plugins=Node();conf.supybot.directories=Node()
conf.supybot.protocols=Node();conf.supybot.protocols.ssl=Node()
conf.supybot.protocols.ssl.verifyCertificates=Node(True)
conf.supybot.log=Node();conf.supybot.log.level=Node('INFO')
conf.supybot.networks=Node();conf.supybot.networks.test=Node();conf.supybot.networks.test.ssl=Node(True)
def register(name,*a):
    if not hasattr(conf.supybot.plugins,name):setattr(conf.supybot.plugins,name,Node())
    return getattr(conf.supybot.plugins,name)
conf.registerPlugin=register
conf.registerGlobalValue=lambda group,name,value:setattr(group,name,value)
registry=types.ModuleType('supybot.registry');registry.String=lambda default,*args:Node(default)
callbacks=types.ModuleType('supybot.callbacks');callbacks.Plugin=Plugin
ircdb=types.ModuleType('supybot.ircdb');ircdb.checkCapability=lambda prefix,*args,**kwargs:prefix.startswith('Owner!')
ircmsgs=types.ModuleType('supybot.ircmsgs');ircmsgs.IrcMsg=IrcMsg;ircmsgs.privmsg=lambda target,body:IrcMsg('PRIVMSG',(target,body))
commands=types.ModuleType('supybot.commands');commands.wrap=lambda fn,*a:fn;commands.optional=lambda item:item
for sub,module in [('conf',conf),('registry',registry),('callbacks',callbacks),('ircdb',ircdb),('ircmsgs',ircmsgs),('commands',commands)]:
    setattr(supybot,sub,module);sys.modules['supybot.'+sub]=module
sys.modules['supybot']=supybot

from NetworkEnforcer.core import Store,Detector,parse_identity
from NetworkEnforcer.review import MonitorPolicy
from NetworkEnforcer.results import ResultTracker,QUEUED,TIMEOUT,SUCCESS
from NetworkEnforcer.action_policy import ActionPolicy
from NetworkEnforcer.staff_access import StaffAccess,allowed
from NetworkEnforcer.plugin import NetworkEnforcer
from AutoOper.plugin import AutoOper

class FakeIrc:
    network='test';nick='Bot';sasl_authenticated=True
    def __init__(self):
        self.state=types.SimpleNamespace(capabilities_ack={'account-notify','extended-join'},
            channels={'#enforcer':types.SimpleNamespace(users=set())},
            nickToAccount=lambda nick:{'Owner':'owner-account','Staff':'staff-account'}.get(nick),
            nickToHostmask=lambda nick:nick+'!u@example.invalid')
        self.sent=[]
    def queueMsg(self,msg):self.sent.append(msg)
def msg(nick,target='Bot',prefix=None):
    return types.SimpleNamespace(nick=nick,prefix=prefix or nick+'!u@example.invalid',server_tags={},args=(target,'command'))

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.s=Store(self.root/'db.sqlite3')
        self.policy=MonitorPolicy(self.s)
        self.results=ResultTracker(self.s,'Bot')
        self.engine=ActionPolicy(self.s,self.policy,'#enforcer')
        self.staff=StaffAccess(self.s,'owner-account')
        self.ident=dict(nick='Tester',account='tester',host='example.invalid',prefix='Tester!u@example.invalid')
    def tearDown(self):
        self.s.close();self.tmp.cleanup()
    def event(self,kind,target,reason,status,t):
        i=self.s.event(kind,'test',target,'#test',reason,status)
        with self.s.db:self.s.db.execute('UPDATE incidents SET ts=? WHERE id=?',(t,i))
        return i
    def test_persistence_and_whitelist(self):
        self.assertTrue(self.s.matched('white',nick='NickServ'))
        self.assertFalse(self.s.matched('white',account='previous-network-owner'))
        self.s.put('black','account','tester','sample','owner')
        self.s.close();self.s=Store(self.root/'db.sqlite3')
        self.assertTrue(self.s.matched('black',**self.ident))
    def test_detector_and_policy(self):
        d=Detector()
        for i in range(4):self.assertIsNone(d.hit('x','repeat',i))
        self.assertEqual(d.hit('x','repeat',4),'repeat flood')
        for i in range(11):self.assertIsNone(self.policy.crossed(self.ident,'#a',str(i),i/10))
        self.assertEqual(self.policy.crossed(self.ident,'#b','last',1.1),'cross-channel message flood')
        for i in range(19):self.assertEqual(self.policy.connect('srv',i/10),0)
        self.assertEqual(self.policy.connect('srv',1.9),20)
    def test_review_gate_and_emergency(self):
        self.engine.set_action('repeat','kill');self.engine.set_channel('#a','enforce');self.s.set_mode('enforce')
        self.assertEqual(self.engine.eligible('repeat','#a',self.ident,True),'alert')
        for i in range(3):
            eid=self.event('FLOOD','Tester','test','observed',int(time.time())-i*120)
            self.policy.queue(eid,self.ident);self.policy.decide(eid,'confirmed','owner')
        self.assertTrue(self.s.matched('black',**self.ident))
        self.assertEqual(self.engine.eligible('repeat','#a',self.ident,True),'kill')
        self.assertEqual(self.engine.eligible('repeat','#other',self.ident,True),'alert')
        self.assertEqual(self.engine.eligible('repeat','#a',self.ident,False),'alert')
        self.s.put('white','account','tester','trusted','owner')
        self.assertEqual(self.engine.eligible('repeat','#a',self.ident,True),'alert')
        self.engine.stop();self.assertTrue(self.engine.stopped())
        self.engine.resume();self.assertEqual(self.s.mode(),'monitor')
        with self.assertRaises(ValueError):self.engine.set_action('connection','kill')
    def test_notice_evidence(self):
        target='Tester';reason='test'
        k=self.event('KILL',target,reason,QUEUED,100)
        n=self.event('SERVER NOTICE','server.example.invalid','*** Notice -- Received KILL message for Tester!u@example.invalid. From Bot Path: server.example.invalid (test)','observed',100)
        e=self.event('SERVER NOTICE','server.example.invalid','*** Notice -- Client exiting: Tester (u@example.invalid) [Killed (Bot (test))] [192.0.2.2]','observed',100)
        stale=self.event('KILL','Other',reason,QUEUED,110)
        self.assertEqual(self.results.reconcile(True,now=200),[(k,'KILL','Tester')])
        self.assertEqual(self.results.one(k)[1],[n,e])
        self.assertEqual(self.results.one(stale)[0]['status'],TIMEOUT)
        self.assertEqual(self.results.reconcile(True,now=200),[])
    def test_roles_and_account_verification(self):
        self.assertFalse(allowed('observer','kill','Tester test'))
        self.assertFalse(allowed('operator','akill','Tester 2w test'))
        self.assertFalse(allowed('administrator','mode','enforce'))
        self.assertFalse(allowed('administrator','policy','repeat kill'))
        cfg=conf.supybot.plugins.NetworkEnforcer
        cfg.network.value='test';cfg.ownerAccount.value='owner-account';cfg.operatorNick.value='Bot'
        conf.supybot.directories.data=Node(str(self.root/'plugin-data'))
        irc=FakeIrc();plugin=NetworkEnforcer(irc)
        self.assertEqual(plugin._role(irc,msg('Owner')),'owner')
        self.assertFalse(plugin._role(irc,msg('Owner',prefix='Owner!u@other.invalid')))
        plugin.access.grant('staff-account','operator','owner-account')
        self.assertEqual(plugin._role(irc,msg('Staff')),'operator')
        plugin.access.revoke('staff-account');self.assertFalse(plugin._role(irc,msg('Staff')))
        plugin.die()
    def test_autooper(self):
        cfg=conf.supybot.plugins.AutoOper
        cfg.network.value='test';cfg.expectedNick.value='Bot';cfg.operName.value='Bot'
        path=self.root/'credential';path.write_text('dummy-test-only\n');path.chmod(0o600)
        cfg.credentialFile.value=str(path)
        irc=FakeIrc();plug=AutoOper(irc)
        conf.supybot.networks.test.ssl.value=False
        plug.do001(irc,None);self.assertFalse(irc.sent)
        conf.supybot.networks.test.ssl.value=True
        irc.sasl_authenticated=False;plug.do001(irc,None);self.assertFalse(irc.sent)
        irc.sasl_authenticated=True
        path.chmod(0o644);plug.do001(irc,None);self.assertFalse(irc.sent)
        path.chmod(0o600)
        plug.do001(irc,None);self.assertEqual(irc.sent[0].command,'OPER')
        plug.do381(irc,None);self.assertEqual(irc.sent[-1].command,'PRIVMSG')
        self.assertTrue(plug.confirmed)

if __name__=='__main__':unittest.main()
