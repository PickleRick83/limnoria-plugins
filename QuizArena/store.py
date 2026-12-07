"""SQLite persistence for completed games, daily claims, recent prompts and custom questions."""
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from contextlib import contextmanager
import json
import sqlite3
from dataclasses import asdict
from .core import QuizError, question

class Store:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS games(
              id TEXT PRIMARY KEY, scope TEXT NOT NULL, ended TEXT NOT NULL, mode TEXT NOT NULL,
              rounds INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS results(
              game TEXT NOT NULL, player TEXT NOT NULL, display TEXT NOT NULL,
              points INTEGER NOT NULL, correct INTEGER NOT NULL, won INTEGER NOT NULL,
              streak INTEGER NOT NULL, categories TEXT NOT NULL,
              PRIMARY KEY(game,player), FOREIGN KEY(game) REFERENCES games(id));
            CREATE INDEX IF NOT EXISTS games_scope ON games(scope,ended);
            CREATE INDEX IF NOT EXISTS results_player ON results(player);
            CREATE TABLE IF NOT EXISTS recent(
              seq INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT NOT NULL, qid TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS recent_scope ON recent(scope,seq);
            CREATE TABLE IF NOT EXISTS daily(
              scope TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY(scope,day));
            CREATE TABLE IF NOT EXISTS custom(
              id TEXT PRIMARY KEY, data TEXT NOT NULL);
            """)

    @contextmanager
    def db(self):
        conn=sqlite3.connect(self.path,timeout=5)
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            with conn:yield conn
        finally:conn.close()

    def recent(self,scope):
        with self.db() as conn:
            return [r[0] for r in conn.execute("SELECT qid FROM recent WHERE scope=? ORDER BY seq DESC LIMIT 100",(scope,))]

    def mark(self,scope,qid):
        with self.db() as conn:
            conn.execute("INSERT INTO recent(scope,qid) VALUES (?,?)",(scope,qid))
            conn.execute("DELETE FROM recent WHERE scope=? AND seq NOT IN (SELECT seq FROM recent WHERE scope=? ORDER BY seq DESC LIMIT 100)",(scope,scope))

    def claim_daily(self,scope,day):
        with self.db() as conn:
            cur=conn.execute("INSERT OR IGNORE INTO daily VALUES (?,?)",(scope,day))
            return cur.rowcount==1

    def finish(self,game,ended=None):
        if not game.completed:return False
        ended=ended or datetime.now(timezone.utc)
        with self.db() as conn:
            cur=conn.execute("INSERT OR IGNORE INTO games VALUES (?,?,?,?,?)",
                             (game.id,game.scope,ended.isoformat(),game.mode,len(game.played)))
            if cur.rowcount!=1:return False
            conn.executemany("INSERT INTO results VALUES (?,?,?,?,?,?,?,?)",[
                (game.id,p.key,p.display,p.points,p.correct,int(p.key in game.winners),p.best_streak,json.dumps(p.categories,sort_keys=True))
                for p in game.players.values()])
        return True

    def leaderboard(self,scope,period="all",now=None):
        now=now or datetime.now(timezone.utc)
        args=[scope]
        sql="""SELECT r.player, max(r.display), sum(r.points), sum(r.correct), count(*), sum(r.won),max(r.points),max(r.streak)
               FROM results r JOIN games g ON r.game=g.id WHERE g.scope=?"""
        if period=="weekly":
            first=(now-timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0,microsecond=0)
        elif period=="monthly":
            first=now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
        else:first=None
        if first:
            sql+=" AND g.ended>=?";args.append(first.isoformat())
        sql+=" GROUP BY r.player ORDER BY sum(r.points) DESC, sum(r.correct) DESC,r.player"
        with self.db() as conn:return conn.execute(sql,args).fetchall()

    def stats(self,scope,player):
        with self.db() as conn:
            rows=conn.execute("""SELECT r.display,r.points,r.correct,r.won,r.streak,r.categories
               FROM results r JOIN games g ON r.game=g.id WHERE g.scope=? AND r.player=? ORDER BY g.ended""",(scope,player)).fetchall()
        if not rows:return None
        counts=Counter()
        current=longest=0
        for row in rows:
            counts.update(json.loads(row[5]))
            current=current+1 if row[3] else 0;longest=max(longest,current)
        return dict(display=rows[-1][0],points=sum(r[1] for r in rows),correct=sum(r[2] for r in rows),
                    games=len(rows),wins=sum(r[3] for r in rows),best=max(r[1] for r in rows),
                    streak=max(r[4] for r in rows),win_streak=longest,categories=counts)

    def custom(self):
        with self.db() as conn:rows=conn.execute("SELECT data FROM custom ORDER BY id").fetchall()
        out=[]
        for (data,) in rows:
            obj=json.loads(data)
            out.append(question(obj["category"],obj["difficulty"],obj["prompt"],obj["answer"],obj["aliases"],obj["hints"],True))
        return out

    def add(self,q):
        with self.db() as conn:
            try:conn.execute("INSERT INTO custom VALUES (?,?)",(q.id,json.dumps(asdict(q),ensure_ascii=False)))
            except sqlite3.IntegrityError as exc:raise QuizError("A custom question with this prompt already exists.") from exc
        return q.id

    def remove(self,id):
        with self.db() as conn:return conn.execute("DELETE FROM custom WHERE id=?",(id,)).rowcount==1
