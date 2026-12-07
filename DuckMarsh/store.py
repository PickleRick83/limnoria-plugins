"""Scoped, transactional persistence of game state and virtual player resources."""
from dataclasses import asdict,fields
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime,timezone,timedelta
import json,sqlite3
from .core import Player,from_saved

class Store:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS players(scope TEXT NOT NULL, player TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(scope,player));
            CREATE TABLE IF NOT EXISTS scores(id INTEGER PRIMARY KEY, scope TEXT NOT NULL, player TEXT NOT NULL, ts TEXT NOT NULL, points INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS scores_scope ON scores(scope,ts,player);
            """)
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=5)
        try:
            with c:yield c
        finally:c.close()
    def get(self,scope,key):
        with self.db() as c:
            row=c.execute("SELECT data FROM players WHERE scope=? AND player=?",(scope,key)).fetchone()
        return from_saved(json.loads(row[0])) if row else None
    def save(self,scope,key,player,score=0):
        with self.db() as c:
            c.execute("INSERT INTO players VALUES (?,?,?) ON CONFLICT(scope,player) DO UPDATE SET data=excluded.data",(scope,key,json.dumps(asdict(player),ensure_ascii=False)))
            if score:
                c.execute("INSERT INTO scores(scope,player,ts,points) VALUES (?,?,?,?)",(scope,key,datetime.now(timezone.utc).isoformat(),score))
    def top(self,scope,weekly=False,limit=5):
        with self.db() as c:
            if weekly:
                now=datetime.now(timezone.utc);since=(now-timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0,microsecond=0)
                rows=c.execute("SELECT p.data,SUM(s.points) FROM scores s JOIN players p ON s.scope=p.scope AND s.player=p.player WHERE s.scope=? AND s.ts>=? GROUP BY s.player ORDER BY SUM(s.points) DESC,s.player LIMIT ?",(scope,since.isoformat(),limit)).fetchall()
                return [(json.loads(data)["display"],pts) for data,pts in rows]
            rows=c.execute("SELECT data FROM players WHERE scope=?",(scope,)).fetchall()
            ps=[from_saved(json.loads(x[0])) for x in rows]
            return [(p.display,p.points) for p in sorted(ps,key=lambda p:(-p.points,p.display.casefold()))[:limit]]
