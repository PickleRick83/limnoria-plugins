
"""Correlate matching observed notices; never treat queueing as proof."""
import re
import time
from .core import fold

KILL_RECEIVED=re.compile(r'^\*\*\* Notice -- Received KILL message for ([^!\s]+)![^\s]+\. From (\S+) Path: \S+ \((.*)\)$',re.I)
KILL_EXIT=re.compile(r'^\*\*\* Notice -- Client exiting: ([^\s]+) \([^)]*\) \[Killed \(([^\s()]+) \((.*)\)\)\](?: \[[^\]]+\])?$',re.I)
AKILL_END=re.compile(r'^Total of\s+\d+\s+entries in AKILL list\.$',re.I)
QUEUED='queued (not confirmed)'
TIMEOUT='unconfirmed (timeout)'
SUCCESS='confirmed success (notice evidence)'

class ResultTracker:
    def __init__(self,store,operator_nick):
        self.db=store.db
        self.operator_nick=fold(operator_nick)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS action_evidence(
          notice_id INTEGER PRIMARY KEY, action_id INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS evidence_action ON action_evidence(action_id);
        CREATE INDEX IF NOT EXISTS incident_kind_time ON incidents(kind,ts);
        """)

    def _used(self,notice_id):
        return self.db.execute('SELECT 1 FROM action_evidence WHERE notice_id=?',(notice_id,)).fetchone() is not None

    def _confirm(self,action,notices):
        if action['status'] not in (QUEUED,TIMEOUT): return False
        if any(self._used(n['id']) for n in notices): return False
        with self.db:
            number=self.db.execute('UPDATE incidents SET status=? WHERE id=? AND status IN (?,?)',
                                   (SUCCESS,action['id'],QUEUED,TIMEOUT)).rowcount
            if not number: return False
            for n in notices:
                self.db.execute('INSERT INTO action_evidence VALUES(?,?)',(n['id'],action['id']))
        return True

    def _candidates(self,notice,kind,seconds,target=None,reason=None):
        rows=self.db.execute('SELECT * FROM incidents WHERE kind=? AND id<? AND ts BETWEEN ? AND ?',
             (kind,notice['id'],notice['ts']-seconds,notice['ts']))
        return [r for r in rows if (target is None or fold(target)==fold(r['target'])) and
                (reason is None or reason==r['reason'])]

    def reconcile(self,backfill=False,now=None):
        now=int(time.time()) if now is None else int(now)
        cutoff=now-(7*86400 if backfill else 90)
        notices=list(self.db.execute("""
           SELECT * FROM incidents
           WHERE kind IN ('SERVER NOTICE','OPERSERV NOTICE') AND ts>=?
           ORDER BY id
        """,(cutoff,)))
        # Build exact evidence indexes so the bounded backfill does not repeatedly
        # scan every other notice when looking for the matching exit/result.
        kills={}
        akill_ends=[]
        for n in notices:
            if n['kind']=='SERVER NOTICE':
                x=KILL_EXIT.fullmatch(n['reason'])
                if x and self.operator_nick and fold(x[2])==self.operator_nick:
                    kills.setdefault((fold(x[1]),x[3]),[]).append(n)
            elif AKILL_END.fullmatch(n['reason']):
                akill_ends.append(n)
        results=[]
        for n in notices:
            if self._used(n['id']): continue
            if n['kind']=='SERVER NOTICE':
                m=KILL_RECEIVED.fullmatch(n['reason'])
                if not m: continue
                target,operator,reason=m.groups()
                if not self.operator_nick or fold(operator)!=self.operator_nick:continue
                candidates=self._candidates(n,'KILL',15,target,reason)
                if len(candidates)!=1: continue
                ends=[r for r in kills.get((fold(target),reason),[]) if
                      r['id']>n['id'] and 0<=r['ts']-n['ts']<=10 and not self._used(r['id'])]
                if len(ends)==1 and self._confirm(candidates[0],(n,ends[0])):
                    results.append((candidates[0]['id'],'KILL',target))
            elif n['kind']=='OPERSERV NOTICE' and n['target']=='OperServ' and n['reason'].strip().lower()=='akill list:':
                candidates=self._candidates(n,'AKILL LIST',20)
                if len(candidates)!=1: continue
                ends=[r for r in akill_ends if r['target']=='OperServ' and r['id']>n['id'] and
                      0<=r['ts']-n['ts']<=20 and not self._used(r['id'])]
                if len(ends)==1 and self._confirm(candidates[0],(n,ends[0])):
                    results.append((candidates[0]['id'],'AKILL LIST','OperServ'))
        # Timeout is deliberately not a failure. Late evidence may still reconcile.
        with self.db:
            self.db.execute('UPDATE incidents SET status=? WHERE status=? AND ts<?',
                            (TIMEOUT,QUEUED,now-60))
        return results

    def one(self,eid):
        r=self.db.execute('SELECT * FROM incidents WHERE id=?',(eid,)).fetchone()
        if r is None: raise ValueError('Incident not found.')
        evidence=[row[0] for row in self.db.execute(
            'SELECT notice_id FROM action_evidence WHERE action_id=? ORDER BY notice_id',(eid,))]
        return r,evidence

    def recent(self,offset=0):
        return list(self.db.execute("""
          SELECT id,kind,target,status FROM incidents
          WHERE status IN (?,?,?,'operator-confirmed success','operator-confirmed failed')
          ORDER BY id DESC LIMIT 8 OFFSET ?
        """,(QUEUED,TIMEOUT,SUCCESS,offset)))
