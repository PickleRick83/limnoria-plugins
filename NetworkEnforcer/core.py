"""Standalone policy and persistent audit storage."""
import fnmatch
import os
import re
import sqlite3
import time
from collections import OrderedDict, deque
from pathlib import Path

PROTECTED = (
    'NickServ', 'ChanServ', 'OperServ', 'MemoServ', 'GroupServ',
    'HostServ', 'HelpServ', 'SaslServ', 'Global', 'BotServ',
)
CONTROL = re.compile(r'[\x00-\x1f\x7f]')
NICK = re.compile(r"^[A-Za-z_\[\]\\`^{}|][A-Za-z0-9_\[\]\\`^{}|\-]{0,63}$")
MASK = re.compile(r'^[^\s@!,:*?]+@[^\s@!,*?]+$|^\*@[^\s@!,*?]+$')

def clean(s, limit=220):
    return CONTROL.sub(' ', str(s)).strip()[:limit]

def fold(s):
    return str(s).lower().translate(str.maketrans('[]\\^', '{}|~'))

def parse_identity(text):
    kind, sep, value = text.partition(':')
    if not sep or kind.lower() not in ('nick','account','host','mask'):
        raise ValueError('Use nick:, account:, host: or mask:.')
    if not value or CONTROL.search(value) or any(c.isspace() for c in value):
        raise ValueError('Invalid identity.')
    if len(value) > 200 or value in ('*','?','*@*','*!*@*'):
        raise ValueError('Identity is too broad.')
    if kind.lower() in ('account','nick') and any(c in value for c in '*?'):
        raise ValueError('Account and nick entries must be exact.')
    return kind.lower(), fold(value)

def matches(kind, value, nick='', account='', host='', prefix=''):
    candidate = {'nick':nick,'account':account,'host':host,'mask':prefix}.get(kind,'')
    return bool(candidate) and fnmatch.fnmatchcase(fold(candidate), value)

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.path.exists():
            fd = os.open(self.path, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
            os.close(fd)
        os.chmod(self.path, 0o600)
        self.db = sqlite3.connect(self.path, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS entries(
          kind TEXT NOT NULL, type TEXT NOT NULL, value TEXT NOT NULL,
          reason TEXT NOT NULL, actor TEXT NOT NULL, created INTEGER NOT NULL,
          expires INTEGER, PRIMARY KEY(kind,type,value));
        CREATE TABLE IF NOT EXISTS incidents(
          id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, kind TEXT NOT NULL,
          actor TEXT NOT NULL, target TEXT NOT NULL, channel TEXT NOT NULL,
          reason TEXT NOT NULL, status TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        """)
        with self.db:
            cur=self.db.execute("INSERT OR IGNORE INTO settings VALUES('mode','monitor')")
            seeded=self.db.execute("SELECT 1 FROM settings WHERE key='seeded'").fetchone()
            if not seeded:
                for nick in PROTECTED:
                    self.put('white','nick',fold(nick),'Initial protected name','setup')
                self.db.execute("INSERT INTO settings VALUES('seeded','yes')")
    def put(self, kind, typ, value, reason, actor, minutes=None):
        now=int(time.time())
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO entries VALUES(?,?,?,?,?,?,?)',
                (kind,typ,value,clean(reason),clean(actor),now,now+minutes*60 if minutes else None))
    def remove(self, kind, typ, value):
        with self.db:
            return self.db.execute('DELETE FROM entries WHERE kind=? AND type=? AND value=?',(kind,typ,value)).rowcount
    def entries(self, kind):
        return list(self.db.execute('SELECT * FROM entries WHERE kind=? AND (expires IS NULL OR expires>?) ORDER BY type,value',(kind,int(time.time()))))
    def matched(self, kind, **identity):
        return next((r for r in self.entries(kind) if matches(r['type'],r['value'],**identity)),None)
    def event(self, kind, actor, target, channel, reason, status):
        with self.db:
            return self.db.execute('INSERT INTO incidents(ts,kind,actor,target,channel,reason,status) VALUES(?,?,?,?,?,?,?)',
                (int(time.time()),clean(kind),clean(actor),clean(target),clean(channel),clean(reason),clean(status))).lastrowid
    def mode(self):
        return self.db.execute("SELECT value FROM settings WHERE key='mode'").fetchone()[0]
    def set_mode(self, mode):
        if mode not in ('monitor','paused','enforce'):
            raise ValueError('Mode must be monitor, paused or enforce.')
        with self.db: self.db.execute("UPDATE settings SET value=? WHERE key='mode'",(mode,))
    def recent(self, count=5, target=None):
        if target:
            return list(self.db.execute('SELECT * FROM incidents WHERE lower(target)=lower(?) ORDER BY id DESC LIMIT ?', (target,count)))
        return list(self.db.execute('SELECT * FROM incidents ORDER BY id DESC LIMIT ?', (count,)))
    def close(self): self.db.close()

class Detector:
    """Bounded in-memory windows; no automatic IP bans."""
    def __init__(self):
        self.windows=OrderedDict()
        self.cooldowns=OrderedDict()
    def hit(self, key, text, now=None):
        now=time.monotonic() if now is None else now
        q=self.windows.setdefault(key,deque(maxlen=25))
        self.windows.move_to_end(key)
        while len(self.windows)>4096: self.windows.popitem(last=False)
        while q and now-q[0][0]>12: q.popleft()
        normal=' '.join(text.lower().split())[:300]
        q.append((now,normal))
        if sum(now-t<=5 for t,_ in q)>=10: return 'message flood'
        if normal and sum(s==normal for _,s in q)>=5: return 'repeat flood'
        return None
    def permitted(self,key,now=None,period=60):
        now=time.monotonic() if now is None else now
        if key in self.cooldowns and now-self.cooldowns[key]<period: return False
        self.cooldowns[key]=now
        self.cooldowns.move_to_end(key)
        while len(self.cooldowns)>8192: self.cooldowns.popitem(last=False)
        return True
