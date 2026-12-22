
"""Cross-channel and connection burst monitoring; operator-reviewed offenses."""
import time
from collections import OrderedDict, deque
from .core import fold, clean

DEFAULTS = {
    'cross_messages': (12, 6, 100),
    'cross_repeat': (5, 3, 50),
    'connect_burst': (20, 5, 200),
    'confirmed_threshold': (3, 2, 20),
    'review_window_days': (7, 1, 30),
    'blacklist_minutes': (1440, 5, 10080),
}

class MonitorPolicy:
    def __init__(self, store):
        self.store = store
        self.db = store.db
        self.cross = OrderedDict()
        self.connections = OrderedDict()
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS review_queue(
            incident_id INTEGER PRIMARY KEY,
            identity_type TEXT NOT NULL,
            identity_value TEXT NOT NULL,
            nick TEXT NOT NULL,
            account TEXT NOT NULL,
            host TEXT NOT NULL,
            prefix TEXT NOT NULL,
            decision TEXT NOT NULL DEFAULT 'pending',
            reviewed_at INTEGER,
            reviewer TEXT
          );
          CREATE INDEX IF NOT EXISTS review_identity
            ON review_queue(identity_type,identity_value,decision,reviewed_at);
        """)
        with self.db:
            for key,(value,_,_) in DEFAULTS.items():
                self.db.execute("INSERT OR IGNORE INTO settings VALUES(?,?)",
                                ('policy.'+key,str(value)))

    def value(self,key):
        return int(self.db.execute('SELECT value FROM settings WHERE key=?',
                                  ('policy.'+key,)).fetchone()[0])

    def change(self,key,value):
        if key not in DEFAULTS: raise ValueError('Unknown policy setting.')
        _,low,high=DEFAULTS[key]
        if not low<=value<=high: raise ValueError(f'{key} must be {low}..{high}.')
        with self.db:
            self.db.execute('UPDATE settings SET value=? WHERE key=?',
                            (str(value),'policy.'+key))

    def identity(self,ident):
        acct=ident.get('account') or ''
        prefix=ident.get('prefix') or ''
        if acct not in ('','*') and not any(c in acct for c in '*?'):
            return ('account', fold(acct))
        if '!' in prefix and '@' in prefix and not any(c in prefix for c in '*?'):
            return ('mask', fold(prefix))
        return None

    def _window(self,table,key,size=256):
        q=table.setdefault(key,deque(maxlen=size))
        table.move_to_end(key)
        while len(table)>4096: table.popitem(last=False)
        return q

    def crossed(self,ident,channel,text,now=None):
        key=self.identity(ident)
        if key is None: return None
        now=time.monotonic() if now is None else now
        q=self._window(self.cross,key)
        while q and now-q[0][0]>12: q.popleft()
        normalized=' '.join(text.casefold().split())[:300]
        q.append((now,fold(channel),normalized))
        recent=[x for x in q if now-x[0]<=5]
        if len(recent)>=self.value('cross_messages') and len({x[1] for x in recent})>=2:
            return 'cross-channel message flood'
        repeated=[x for x in q if x[2]==normalized and normalized]
        if len(repeated)>=self.value('cross_repeat') and len({x[1] for x in repeated})>=2:
            return 'cross-channel repeated messages'
        return None

    def connect(self,server,now=None):
        # Count network activity, never correlate IP addresses or individual clients.
        now=time.monotonic() if now is None else now
        q=self._window(self.connections,fold(server))
        while q and now-q[0]>10: q.popleft()
        q.append(now)
        return len(q) if len(q)>=self.value('connect_burst') else 0

    def queue(self,eid,ident):
        key=self.identity(ident)
        if key is None or self.store.matched('white',**ident): return
        with self.db:
            self.db.execute("""
              INSERT OR IGNORE INTO review_queue
              (incident_id,identity_type,identity_value,nick,account,host,prefix)
              VALUES(?,?,?,?,?,?,?)""",(eid,*key,
              *(ident.get(k) or '' for k in ('nick','account','host','prefix'))))

    def pending(self,offset=0):
        return list(self.db.execute("""
          SELECT r.incident_id,r.nick,r.identity_type,r.identity_value,i.reason
          FROM review_queue r JOIN incidents i ON i.id=r.incident_id
          WHERE r.decision='pending' ORDER BY r.incident_id DESC LIMIT 8 OFFSET ?
        """,(offset,)))

    def decide(self,eid,decision,actor):
        if decision not in ('confirmed','dismissed'): raise ValueError('Invalid decision.')
        with self.db:
            row=self.db.execute('SELECT * FROM review_queue WHERE incident_id=?',(eid,)).fetchone()
            if row is None or row['decision']!='pending':
                raise ValueError('No pending review with that ID.')
            self.db.execute('UPDATE review_queue SET decision=?,reviewed_at=?,reviewer=? WHERE incident_id=?',
                            (decision,int(time.time()),actor,eid))
        ident={k:row[k] for k in ('nick','account','host','prefix')}
        staff=self.db.execute('SELECT 1 FROM delegated_roles WHERE account=?',(fold(ident.get('account') or ''),)).fetchone()
        if decision!='confirmed' or staff or self.store.matched('white',**ident):
            return (0,False)
        # Count at most one confirmed incident per fixed minute of observation.
        cutoff=int(time.time())-86400*self.value('review_window_days')
        count=self.db.execute("""
          SELECT COUNT(DISTINCT CAST(i.ts/60 AS INTEGER))
          FROM review_queue r JOIN incidents i ON i.id=r.incident_id
          WHERE r.identity_type=? AND r.identity_value=? AND
                r.decision='confirmed' AND i.ts>=?
        """,(row['identity_type'],row['identity_value'],cutoff)).fetchone()[0]
        if count<self.value('confirmed_threshold') or self.store.matched('black',**ident):
            return (count,False)
        # Temporary list entry only; never queue a network punishment from this review.
        self.store.put('black',row['identity_type'],row['identity_value'],
            f'{count} reviewed offense windows','review-policy',self.value('blacklist_minutes'))
        return (count,True)

    def offenders(self,offset=0):
        return list(self.db.execute("""
          SELECT r.identity_type,r.identity_value,
                 COUNT(DISTINCT CAST(i.ts/60 AS INTEGER)) AS n
          FROM review_queue r JOIN incidents i ON i.id=r.incident_id
          WHERE r.decision='confirmed' AND i.ts>=?
          GROUP BY r.identity_type,r.identity_value ORDER BY n DESC LIMIT 8 OFFSET ?
        """,(int(time.time())-86400*self.value('review_window_days'),offset)))

    def action_result(self,eid,result):
        if result not in ('success','failed'): raise ValueError('Result must be success or failed.')
        with self.db:
            changed=self.db.execute(
                "UPDATE incidents SET status=? WHERE id=? AND status IN ('queued (not confirmed)','unconfirmed (timeout)')",
                ('operator-confirmed '+result,eid)).rowcount
        if not changed: raise ValueError('No unconfirmed queued action with that ID.')
