"""Deterministic tests of direct answers, modes, hints, persistence and relay scoping."""
import random
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from .core import Game,Rules,question,load_questions,normalize,resolve_category,select_questions,QuizError,categories
from .store import Store
from .routes import parse_groups,endpoint
from .plugin import chunks

def sample(n=0):
    return question("Astronomy",3,"Which planet is home to Olympus Mons?" if n==0 else f"What is the answer to item {n}?",
                    "Mars" if n==0 else str(n),("the red planet",) if n==0 else (),
                    ("It is reddish.","Starts with M.") if n==0 else ("It is a number.","Count the items."))

def game(qs=None,mode="classic",rules=None):
    return Game("test-game","test:#quiz",("test","#quiz"),qs or [sample(),sample(2)],mode,"test:rick","Rick",0,rules or Rules())

class CoreTests(unittest.TestCase):
    def test_bank(self):
        bank=load_questions()
        self.assertEqual(len(bank),10000)
        self.assertEqual(len(categories(bank)),25)
        self.assertEqual(len({q.id for q in bank}),len(bank))
        for q in bank:
            self.assertTrue(q.matches(q.answer.upper()))
            self.assertEqual(len(q.hints),2)
            self.assertTrue(1<=q.difficulty<=5)
        self.assertEqual(resolve_category("tech",bank),"Computers and Technology")

    def test_normalize(self):
        self.assertEqual(normalize("  MARS!  "),"mars")
        self.assertEqual(normalize("U.S.A."),"usa")
        self.assertEqual(normalize("Tenochtitlán"),"tenochtitlan")
        self.assertEqual(normalize("1,024"),"1024")
        self.assertNotEqual(normalize("3.14"),normalize("314"))
        self.assertNotEqual(normalize("C++"),normalize("C"))
        self.assertTrue(sample().matches("the RED planet!"))
        self.assertFalse(sample().matches("I think Mars"))

    def test_timing(self):
        g=game()
        self.assertEqual(g.tick(29),[])
        self.assertEqual(g.tick(30)[0][0],"Question")
        self.assertEqual(g.tick(44.9),[])
        self.assertEqual(g.tick(45)[0][0],"Hint")
        self.assertEqual(g.value,225)
        self.assertEqual(g.tick(60)[0][0],"Hint")
        self.assertEqual(g.value,150)
        self.assertEqual(g.answer("test:ben","Ben","mars",61)[0][0],"Correct")
        self.assertEqual(g.players["test:ben"].points,150)
        self.assertEqual(g.answer("test:rick","Rick","MARS",61.1),[])
        self.assertEqual(g.tick(70.9),[])
        self.assertEqual(g.tick(71)[0][0],"Question")
        self.assertEqual(g.tick(116)[0][0],"Time")
        self.assertTrue(g.completed)

    def test_manual_hint_spacing(self):
        g=game();g.tick(30)
        with self.assertRaises(QuizError):g.hint("test:rick",31)
        g.hint("test:rick",35);self.assertEqual(g.value,225)
        with self.assertRaises(QuizError):g.hint("test:rick",35.1)
        g.hint("test:rick",43);self.assertEqual(g.value,150)
        with self.assertRaises(QuizError):g.hint("test:rick",55)

    def test_wrong_guesses_silent_and_auto_join(self):
        g=game();g.tick(30)
        self.assertEqual(g.answer("test:other","Other","Jupiter",32),[])
        self.assertNotIn("test:other",g.players)
        events=g.answer("test:other","Other","mArS!",33)
        self.assertEqual(events[0][0],"Correct")
        self.assertEqual(g.players["test:other"].points,300)

    def test_solo(self):
        g=game(mode="solo");g.tick(30)
        self.assertEqual(g.answer("test:other","Other","mars",32),[])
        self.assertEqual(g.answer("test:rick","Rick","mars",32)[0][0],"Correct")

    def test_teams(self):
        g=game(mode="teams");g.join("test:ben","Ben","blue")
        g.tick(30);g.answer("test:ben","Ben","mars",31)
        self.assertIn("Blue: 300",g.team_standings())

    def test_survival(self):
        g=game(qs=[sample(),sample(1),sample(2),sample(3)],mode="survival")
        g.join("test:ben","Ben");g.tick(30)
        g.answer("test:rick","Rick","Mars",31)
        self.assertEqual(g.players["test:ben"].lives,2)
        g.tick(41);g.answer("test:rick","Rick","1",42)
        g.tick(52);g.answer("test:rick","Rick","2",53)
        self.assertTrue(g.completed);self.assertEqual(g.players["test:ben"].lives,0)
        self.assertEqual(g.winners,{"test:rick"})

    def test_stop_lobby_insufficient(self):
        g=game(mode="teams");g.tick(30)
        self.assertEqual(g.phase,"finished");self.assertFalse(g.completed)

    def test_skip_vote(self):
        g=game();g.join("test:ben","Ben");g.tick(30)
        self.assertIn("1/2",g.skip("test:ben",34)[0][1])
        self.assertEqual(g.skip("test:ben",35)[0][0],"Game")
        self.assertEqual(g.skip("test:rick",36)[0][0],"Time")

    def test_leave_and_join(self):
        g=game();g.join("test:ben","Ben");g.tick(30)
        g.leave("test:ben")
        self.assertEqual(g.answer("test:ben","Ben","Mars",31),[])
        g.join("test:ben","Ben")
        self.assertEqual(g.answer("test:ben","Ben","Mars",32)[0][0],"Correct")

    def test_deadline(self):
        g=game();g.tick(30)
        self.assertEqual(g.answer("test:rick","Rick","Mars",75),[])
        self.assertEqual(g.tick(75)[0][0],"Time")

    def test_selection(self):
        bank=load_questions();r=random.Random(42)
        used=[x.id for x in bank[:100]]
        selection=select_questions(bank,10,used,randomizer=r)
        self.assertFalse(set(used)&{q.id for q in selection})
        self.assertEqual(len({q.id for q in selection}),10)
        self.assertTrue(all(q.difficulty>=4 for q in select_questions(bank,10,difficulty={4,5},randomizer=r)))
        with self.assertRaises(QuizError):select_questions([q for q in bank if q.category=="Science"][:10],11,category="Science")

    def test_store(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"test.db";s=Store(db)
            self.assertTrue(s.claim_daily("s","2026-12-06"))
            self.assertFalse(Store(db).claim_daily("s","2026-12-06"))
            g=game(qs=[sample()]);g.tick(30);g.answer("test:rick","Rick","Mars",31)
            s.mark(g.scope,g.current.id)
            self.assertEqual(s.recent(g.scope),[g.current.id])
            now=datetime(2026,12,6,13,tzinfo=timezone.utc)
            self.assertTrue(s.finish(g,now));self.assertFalse(s.finish(g,now))
            s2=Store(db);st=s2.stats(g.scope,"test:rick")
            self.assertEqual((st["points"],st["correct"],st["wins"]),(300,1,1))
            self.assertEqual(s2.leaderboard(g.scope,"weekly",now)[0][2],300)
            self.assertEqual(s2.leaderboard("another"),[])
            q=question("Science",3,"What is a custom test question?","sample",[],("A clue.","Another clue."),True)
            s2.add(q);self.assertEqual(s2.custom(),[q]);self.assertTrue(s2.remove(q.id))
            self.assertEqual(s2.custom(),[])

    def test_relay(self):
        groups=parse_groups("dalnet:#engineering,systemhalt:#engineering;dalnet:#flux,systemhalt:#flux")
        x=groups[endpoint("dalnet","#engineering")];y=groups[endpoint("systemhalt","#engineering")]
        self.assertEqual(x,y);self.assertEqual(x[1],("dalnet","#engineering"))
        self.assertNotEqual(x,groups[endpoint("dalnet","#flux")])
        with self.assertRaises(QuizError):parse_groups("dalnet:#a,systemhalt:#a;dalnet:#a,systemhalt:#b")

    def test_chunks(self):
        text=("漢字 hello ")*100
        pieces=chunks(text)
        self.assertTrue(all(len(s.encode())<=315 for s in pieces))
        self.assertEqual(" ".join(pieces)," ".join(text.split()))

    def test_empty_scheduled_daily(self):
        g=Game("daily","s",("test","#quiz"),[sample()],"daily","","",0,Rules())
        self.assertEqual(g.players,{})
        self.assertEqual(g.tick(30)[0][0],"Question")
        g.answer("test:ben","Ben","mars",31)
        self.assertTrue(g.completed)
        self.assertEqual(g.winners,{"test:ben"})
