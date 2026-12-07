import unittest,random,tempfile
from pathlib import Path
from .core import *
from .routes import parse_groups
from .store import Store
class Roll:
    def __init__(self,*n):self.n=list(n)
    def randrange(self,*a):return self.n.pop(0) if self.n else 99

def e(i,weather="Clear",phase="Day",golden=False):
    return Encounter(SPECIES[i],weather,40,1,phase,golden)

class CoreTests(unittest.TestCase):
    def test_starter(self):
        p=Player("Rick");self.assertEqual((p.coins,p.ammo,p.inventory["standard"]),(50,6,18))
    def test_hit(self):
        p=Player("Rick")
        r=play(p,e(0),"shoot",2,Roll(99,0))
        self.assertTrue(r.resolved);self.assertEqual((p.points,p.ammo,p.coins,p.hits),(100,5,62,1))
        self.assertEqual(p.fastest_ms,1000);self.assertEqual(p.collection["Pond duck"],1)
    def test_miss_escape(self):
        p=Player("Rick")
        r=play(p,e(1),"shoot",2,Roll(99,99,0))
        self.assertFalse(r.resolved);self.assertTrue(r.escaped);self.assertEqual((p.points,p.ammo,p.misses),(0,5,1))
        p.equipped["barrel"]="silencer"
        self.assertFalse(play(p,e(1),"shoot",2,Roll(99,99,10)).escaped)
    def test_penalty_no_xp_loss(self):
        p=Player("Rick",points=100)
        r=play(p,e(5),"shoot",2,Roll(99))
        self.assertFalse(r.resolved);self.assertEqual((p.points,p.coins,p.penalties),(100,40,1))
        self.assertTrue(play(p,e(5),"photo",2).resolved)
    def test_rescue(self):
        p=Player("Rick",equipped={"rescue":"rescuekit"})
        with self.assertRaises(MarshError):play(p,e(6),"photo",2)
        self.assertEqual(play(p,e(6),"rescue",2).score,312)
    def test_expiration(self):
        p=Player("Rick")
        with self.assertRaises(MarshError):play(p,e(0),"shoot",40)
        self.assertEqual(p.ammo,6)
    def test_empty(self):
        with self.assertRaises(MarshError):play(Player("R",ammo=0),e(0),"shoot",2)
    def test_auto_equip_and_unlock(self):
        p=Player("Rick",coins=1000,points=9000)
        buy(p,"sights");buy(p,"scope")
        self.assertEqual(p.equipped["optic"],"scope");self.assertIn("sights",p.owned)
        self.assertEqual(p.points,9000)
        equip(p,"sights");self.assertTrue(p.has("sights"))
        with self.assertRaises(MarshError):buy(p,"magazine")
        with self.assertRaises(MarshError):buy(p,"scope")
    def test_ammo_switch(self):
        p=Player("Rick",coins=200,points=4000,ammo=3)
        buy(p,"premium",2)
        self.assertEqual((p.selected_ammo,p.loaded_type,p.inventory["premium"]),( "premium","standard",12))
        reload_ammo(p,1000)
        self.assertEqual((p.ammo,p.loaded_type,p.inventory["standard"],p.inventory["premium"]),(6,"premium",21,6))
    def test_emergency(self):
        p=Player("R",ammo=0,coins=0,inventory={})
        self.assertEqual(reload_ammo(p,1000),6)
        p.ammo=0
        with self.assertRaises(MarshError):reload_ammo(p,1001)
    def test_jam_and_clean(self):
        p=Player("R",condition=20)
        r=play(p,e(0),"shoot",2,Roll(0))
        self.assertEqual(r.label,"Jam");self.assertTrue(p.jammed);self.assertEqual(p.ammo,6)
        clean_gun(p);self.assertFalse(p.jammed);self.assertEqual(p.condition,40)
        p.inventory["cleaningkit"]=1;clean_gun(p,True);self.assertEqual(p.condition,100)
    def test_daily_once(self):
        p=Player("Rick")
        for _ in range(3):play(p,e(5),"photo",2,day="2026-12-06")
        self.assertEqual(p.points,665)
        play(p,e(5),"photo",2,day="2026-12-06")
        self.assertEqual(p.points,845)
        refresh_daily(p,"2026-12-07");self.assertFalse(p.daily_claimed)
    def test_golden(self):
        p=Player("Rick")
        r=play(p,e(0,golden=True),"shoot",2,Roll(99,0))
        self.assertEqual((r.score,p.coins),(125,65))
    def test_flocks_and_rarity(self):
        rng=random.Random(123);counts={};flocks=0
        for _ in range(2500):
            obj=encounter(0,40,rng,phase="Night");counts[obj.species.name]=counts.get(obj.species.name,0)+1
            flocks+=bool(obj.remaining)
            self.assertLessEqual(len(obj.remaining),2)
        self.assertEqual(len(counts),9);self.assertGreater(flocks,0)
        self.assertLess(counts["Prismwing"],counts["Pond duck"])
    def test_persistence_and_migration(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"test.db")
            import json
            old={"display":"Rick","points":9000,"coins":23,"ammo":7,"hits":9,"focus":1,"lens":1,"kit":1,"satchel":1}
            with s.db() as c:c.execute("INSERT INTO players VALUES (?,?,?)",("a","n:rick",json.dumps(old)))
            p=s.get("a","n:rick");self.assertEqual((p.points,p.coins,p.ammo,p.capacity),(9000,23,7,9));self.assertTrue(p.has("sights"))
            self.assertTrue(p.has("camera"))
            s.save("a","n:rick",p,100)
            s2=Store(s.path);self.assertEqual(s2.get("a","n:rick"),p)
            self.assertEqual(s2.top("a"),[("Rick",9000)]);self.assertEqual(s2.top("a",True),[("Rick",100)])
    def test_routes(self):
        group=parse_groups("network1:#duck,network2:#duck")
        self.assertEqual(group[("network2","#duck")][1],("network1","#duck"))
        with self.assertRaises(MarshError):parse_groups("a:#x,a:#x")
