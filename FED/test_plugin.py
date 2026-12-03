"""Offline command-dispatch tests with minimal Limnoria stubs."""
import sys,types
from pathlib import Path
from decimal import Decimal
import unittest

# Test the actual command handler without requiring a configured Limnoria bot.
package=types.ModuleType("FED"); package.__path__=[str(Path(__file__).parent)];sys.modules["FED"]=package
supybot=types.ModuleType("supybot")
class Plugin:
    def __init__(self,irc):pass
supybot.callbacks=types.SimpleNamespace(Plugin=Plugin)
supybot.ircutils=types.SimpleNamespace(bold=lambda s:s,mircColor=lambda s,c:s)
sys.modules["supybot"]=supybot
cmds=types.ModuleType("supybot.commands");cmds.wrap=lambda f,args:f;cmds.optional=lambda *a:a
sys.modules["supybot.commands"]=cmds
from FED.plugin import FED
from FED.client import FedError

D=Decimal
class Fake:
    def debt(self,period=None,count=1):
        return [{"record_date":period or "2026-12-01","tot_pub_debt_out_amt":"100.25","debt_held_public_amt":"80.10","intragov_hold_amt":"20.15"},{"record_date":"2026-11-30","tot_pub_debt_out_amt":"101.10"}][:count]
    def budget(self,period=None,ytd=False):return ("2026-10-31","2027",D(100),D(150),D(-50))
    def cash(self,metric,period=None):return ("2026-12-01",D(100000000))
    def top(self,kind,period=None):return ("2026-10-31",[("One",D(50)),("Two",D(25))])
    def limit(self,period=None):return ("2026-12-01",D(100),D(90),D(10))
    def refunds(self,period=None):return ("2026-12-01",D(1),D(2),D(3))
    taxes=refunds
    def rates(self,period=None):return ("2026-10-31",[("Treasury Bills","4.1")])
    def interest(self,period=None):return ("2026-10-31",D(100),D(200))
    def securities(self,period=None):return ("2026-10-31",[("Bills",D(100))])
    def auctions(self,upcoming=False):return [{"security_desc":"Bill","comp_auction_close_date":"2026-12-02","offering_amt":"1000000000","high_rate":None if upcoming else "4.1"}]
    def exchange(self,country):return {"country_currency_desc":"Canada-Dollar","exchange_rate":"1.418","record_date":"2026-09-30","effective_date":"2026-09-30"}
    def query(self,route,params,fresh=False):
        assert fresh
        return {"data":self.debt()}

class IRC:
    def __init__(self):self.lines=[];self.errors=[]
    def reply(self,s,**kwargs):self.lines.append(s)
    def error(self,s,**kwargs):self.errors.append(s)

class Tests(unittest.TestCase):
    def setUp(self):
        self.irc=IRC();self.plugin=FED(self.irc);self.plugin._api=lambda:Fake()
    def test_commands(self):
        cases={"":"FED Debt","summary":"FED Budget","help":"FED Help","status":"Operational","debt":"Total:","debt exact":"$100.25","debt 2024-12-31":"2024-12-31","public":"Debt held by the public","intragov":"Intragovernmental","change":"-$0.85","history":"Debt history","debtlimit":"Subject to limit","budget":"Deficit:","revenue":"Receipts:","spending":"Outlays:","deficit":"Deficit:","ytd":"FY 2027","revenue top":"Revenue top","spending top":"Spending top","cash":"TGA closing balance","deposits":"TGA deposits","withdrawals":"TGA withdrawals","refunds":"Business and individual refunds","taxes":"Reported tax-deposit categories","rates":"4.1%","interest":"Interest expense","securities":"Securities","auctions":"High discount rate","upcoming":"Upcoming auction","exchange Canada":"1.418 per USD"}
        for command,expected in cases.items():
            with self.subTest(command=command):
                self.irc.lines.clear();self.irc.errors.clear()
                self.plugin.fed(self.irc,None,[],command)
                self.assertFalse(self.irc.errors,(command,self.irc.errors))
                self.assertIn(expected,"\n".join(self.irc.lines))
    def test_invalid_syntax(self):
        self.plugin.fed(self.irc,None,[],"unknown")
        self.assertIn("Unknown FED command",self.irc.errors[-1])
        self.plugin.fed(self.irc,None,[],"exchange")
        self.assertIn("Usage:",self.irc.errors[-1])

if __name__=="__main__":unittest.main()
