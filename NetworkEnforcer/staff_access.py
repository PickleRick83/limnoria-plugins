
"""Role assignment and explicit command-level authorization."""
import re
import time
from .core import fold, MASK

ROLES=('observer','operator','administrator')
READ_ONLY={
    'help','','operstatus','status','stats','report','results','result',
    'database','incidents','history','offenders','topoffenders','channels','akilllist'
}
CATEGORIES={'flood','repeat','cross','spam','join','connection'}

def account_name(text):
    prefix,sep,value=text.partition(':')
    if not sep or prefix.lower()!='account' or not re.fullmatch(r'[A-Za-z0-9_\-\[\]\\`^{}|.]{1,64}',value):
        raise ValueError('Use an exact account:name, not a nick or mask.')
    return fold(value)

def minutes(value):
    m=re.fullmatch(r'([1-9][0-9]{0,4})([mhdw]?)',value)
    if not m:return None
    return int(m[1])*{'':1,'m':1,'h':60,'d':1440,'w':10080}[m[2]]

def allowed(role,action,body):
    if role=='owner':return True
    if role not in ROLES:return False
    words=body.split()
    sub=words[0].lower() if words else ''
    if action in READ_ONLY or action=='confirm':return True
    if action=='operator':return words==['whoami']
    if action=='emergency':
        return sub in ('','status') or (sub=='stop' and role in ('operator','administrator')) or (sub=='resume' and role=='administrator')
    if action in ('whitelist','blacklist'):
        if sub in ('list','check'):return True
        return role=='administrator' and sub in ('add','remove')
    if action=='review':
        return sub in ('','list') or role in ('operator','administrator') and sub in ('confirm','dismiss')
    if action=='policy':
        if sub in ('','list','show'):return True
        if role!='administrator':return False
        # Changing offense thresholds could indirectly re-arm punishment.
        if len(words)==3 and sub=='set':
            return words[1] in ('cross_messages','cross_repeat','connect_burst','blacklist_minutes')
        return len(words)==2 and sub in CATEGORIES and words[1] in ('alert','warn')
    if action=='channel':
        if len(words)==1:return True
        return role=='administrator' and len(words)==2 and words[1] in ('monitor','ignore')
    if action=='mode':
        return role=='administrator' and words in (['monitor'],['paused'])
    if action=='spam':
        return sub=='list' or role=='administrator' and sub in ('add','remove')
    if role not in ('operator','administrator'):return False
    if action=='kill':return True
    if action in ('kline','akill'):
        return len(words)>=3 and minutes(words[1]) is not None and minutes(words[1])<=10080
    if action=='unkline':
        return len(words)==1 and MASK.fullmatch(words[0]) is not None and '/' not in words[0]
    if action=='unakill':
        return len(words)==1 and (words[0].isdigit() or MASK.fullmatch(words[0]) is not None and '/' not in words[0])
    if action=='action':return len(words)==3 and sub=='result'
    return False

class StaffAccess:
    def __init__(self,store,owner):
        self.db=store.db
        self.owner=fold(owner)
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS delegated_roles(
            account TEXT PRIMARY KEY, role TEXT NOT NULL,
            granted_by TEXT NOT NULL, granted_at INTEGER NOT NULL
          );
        """)

    def role(self,account,owner_authenticated=False):
        if not account:return ''
        name=fold(account)
        if name==self.owner:return 'owner' if owner_authenticated else ''
        row=self.db.execute('SELECT role FROM delegated_roles WHERE account=?',(name,)).fetchone()
        return row[0] if row and row[0] in ROLES else ''

    def is_staff(self,account):
        if not account or account=='*':return False
        name=fold(account)
        return name==self.owner or bool(self.role(name))

    def grant(self,account,role,actor):
        if account==self.owner:raise ValueError('Owner account cannot be delegated.')
        if role not in ROLES:raise ValueError('Role must be observer, operator or administrator.')
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO delegated_roles VALUES(?,?,?,?)',
                            (account,role,actor,int(time.time())))

    def revoke(self,account):
        with self.db:
            return self.db.execute('DELETE FROM delegated_roles WHERE account=?',(account,)).rowcount

    def entries(self,offset=0):
        return list(self.db.execute('SELECT * FROM delegated_roles ORDER BY account LIMIT 10 OFFSET ?',(offset,)))
