
"""Persistent channel settings and conservative automatic response gates."""
import time
from .core import fold

CATEGORIES=('flood','repeat','cross','spam','join','connection')
KILL_CATEGORIES=('flood','repeat')

class ActionPolicy:
    def __init__(self,store,review,alert_channel):
        self.store=store
        self.alert_channel=fold(alert_channel)
        self.review=review
        self.db=store.db
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS channel_policy(
            channel TEXT PRIMARY KEY, mode TEXT NOT NULL
          );
        """)
        with self.db:
            for kind in CATEGORIES:
                self.db.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',('response.'+kind,'alert'))
            self.db.execute("INSERT OR IGNORE INTO settings VALUES('emergency_stop','0')")
        self.warn_times=[]
        self.kill_times=[]

    def stopped(self):
        return self.db.execute("SELECT value FROM settings WHERE key='emergency_stop'").fetchone()[0]=='1'

    def stop(self):
        with self.db:
            self.db.execute("UPDATE settings SET value='1' WHERE key='emergency_stop'")
            self.db.execute("UPDATE settings SET value='paused' WHERE key='mode'")

    def resume(self):
        # Never re-arm prior global enforcement settings automatically.
        with self.db:
            self.db.execute("UPDATE settings SET value='0' WHERE key='emergency_stop'")
            self.db.execute("UPDATE settings SET value='monitor' WHERE key='mode'")

    def get_action(self,kind):
        if kind not in CATEGORIES: raise ValueError('Unknown policy category.')
        return self.db.execute('SELECT value FROM settings WHERE key=?',('response.'+kind,)).fetchone()[0]

    def set_action(self,kind,action):
        if kind not in CATEGORIES: raise ValueError('Unknown policy category.')
        if action not in ('alert','warn','kill'): raise ValueError('Use alert, warn or kill.')
        if kind=='connection' and action!='alert': raise ValueError('Connection policy is alert-only.')
        if action=='kill' and kind not in KILL_CATEGORIES: raise ValueError('Automatic KILL is supported only for flood and repeat.')
        with self.db:self.db.execute('UPDATE settings SET value=? WHERE key=?',(action,'response.'+kind))

    def channel(self,name):
        row=self.db.execute('SELECT mode FROM channel_policy WHERE channel=?',(fold(name),)).fetchone()
        return row[0] if row else 'monitor'

    def set_channel(self,name,mode):
        if not name.startswith('#') or len(name)>100 or any(c.isspace() or c in '\x00\r\n,' for c in name):
            raise ValueError('Invalid channel.')
        if fold(name)==self.alert_channel: raise ValueError('The alert channel is notifications-only.')
        if mode not in ('monitor','enforce','ignore'): raise ValueError('Use monitor, enforce or ignore.')
        with self.db:self.db.execute('INSERT OR REPLACE INTO channel_policy VALUES(?,?)',(fold(name),mode))

    def channels(self):
        return list(self.db.execute('SELECT channel,mode FROM channel_policy ORDER BY channel'))

    def eligible(self,kind,channel,ident,oper):
        # Any missing state prevents automatic response; account whitelist takes precedence.
        if self.stopped() or not oper or self.store.mode()!='enforce' or self.channel(channel)!='enforce':
            return 'alert'
        if self.store.matched('white',**ident): return 'alert'
        action=self.get_action(kind)
        if action!='kill': return action
        account=ident.get('account') or ''
        if account in ('','*') or any(c in account for c in '*?'): return 'alert'
        cutoff=int(time.time())-86400*self.review.value('review_window_days')
        count=self.db.execute("""
          SELECT COUNT(DISTINCT CAST(i.ts/60 AS INTEGER))
          FROM review_queue r JOIN incidents i ON i.id=r.incident_id
          WHERE r.identity_type='account' AND r.identity_value=?
            AND r.decision='confirmed' AND i.ts>=?
        """,(fold(account),cutoff)).fetchone()[0]
        if count<self.review.value('confirmed_threshold'): return 'alert'
        return 'kill'

    def rate_ok(self,action,now=None):
        now=time.monotonic() if now is None else now
        if action=='kill':
            self.kill_times=[t for t in self.kill_times if now-t<600]
            return len(self.kill_times)<2
        if action=='warn':
            self.warn_times=[t for t in self.warn_times if now-t<60]
            return len(self.warn_times)<3
        return False

    def note(self,action,now=None):
        now=time.monotonic() if now is None else now
        if action=='kill':self.kill_times.append(now)
        if action=='warn':self.warn_times.append(now)

    def report(self,period,now=None):
        now=int(time.time()) if now is None else int(now)
        if period=='today':cutoff=now-now%86400
        elif period=='weekly':cutoff=now-86400*7
        elif period=='monthly':cutoff=now-86400*30
        else:raise ValueError('Use today, weekly or monthly.')
        total=self.db.execute('SELECT COUNT(*) FROM incidents WHERE ts>=?',(cutoff,)).fetchone()[0]
        counts=list(self.db.execute('SELECT kind,COUNT(*) n FROM incidents WHERE ts>=? GROUP BY kind ORDER BY n DESC LIMIT 8',(cutoff,)))
        successes=self.db.execute("SELECT COUNT(*) FROM incidents WHERE ts>=? AND status IN ('confirmed success (notice evidence)','operator-confirmed success')",(cutoff,)).fetchone()[0]
        unknown=self.db.execute("SELECT COUNT(*) FROM incidents WHERE ts>=? AND status IN ('queued (not confirmed)','unconfirmed (timeout)')",(cutoff,)).fetchone()[0]
        return total,counts,successes,unknown
