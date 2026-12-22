"""IRC network manual console and monitor-only network incident collection."""
import secrets
import time
from pathlib import Path
from supybot import callbacks, conf, ircdb, ircmsgs
from supybot.commands import wrap, optional
from .core import Store, Detector, clean, fold, parse_identity, NICK, MASK, CONTROL, matches

from .review import MonitorPolicy, DEFAULTS
from .results import ResultTracker
from .action_policy import ActionPolicy, CATEGORIES
from .staff_access import StaffAccess, account_name, allowed

class NetworkEnforcer(callbacks.Plugin):
    """Owner-only operator console. See %enforcer help."""
    threaded = False
    version = '1.0.0'

    def __init__(self, irc):
        super().__init__(irc)
        self.network=self.registryValue('network').strip().lower()
        self.channel=self.registryValue('alertChannel').strip()
        self.owner_account=self.registryValue('ownerAccount').strip()
        self.oper_nick=self.registryValue('operatorNick').strip()
        self.server_suffix=self.registryValue('serverSuffix').strip().lower()
        self.operserv_host=self.registryValue('operservHost').strip().lower()
        if not self.channel.startswith('#'):
            raise ValueError('NetworkEnforcer alertChannel must be a channel.')
        if self.server_suffix and not self.server_suffix.startswith('.'):
            raise ValueError('serverSuffix must start with a dot.')
        data_dir=Path(str(conf.supybot.directories.data()))
        self.store=Store(data_dir/'NetworkEnforcer.sqlite3')
        self.detector=Detector()
        self.policy=MonitorPolicy(self.store)
        self.results=ResultTracker(self.store,self.oper_nick)
        self.engine=ActionPolicy(self.store,self.policy,self.channel)
        self.access=StaffAccess(self.store,self.owner_account)
        recovered=self.results.reconcile(backfill=True)
        self.log.info("NetworkEnforcer: backfilled %s confirmed actions.",len(recovered))
        self.pending={}
        self.oper=False
        self.last_actions=[]
        self.auto_actions=[]
        self._service_until=0
        # A restart never silently re-enables automatic punishment.
        if self.store.mode()=='enforce': self.store.set_mode('monitor')

    def die(self):
        self.store.close()
        super().die()

    def _net(self,irc): return bool(self.network and self.owner_account and irc.network.lower()==self.network)
    def _account(self,irc,msg):
        caps = getattr(irc.state,'capabilities_ack',set())
        if 'account-tag' in caps:
            return (getattr(msg,'server_tags',{}).get('account') or '').lower()
        if not {'account-notify','extended-join'}.issubset(caps):
            return ''
        try:
            known = irc.state.nickToHostmask(msg.nick)
            if fold(known) != fold(msg.prefix):
                return ''
            return (irc.state.nickToAccount(msg.nick) or '').lower()
        except (KeyError,ValueError,TypeError):
            return ''
    def _role(self,irc,msg):
        if not self._net(irc) or not msg.args:
            return ''
        if fold(msg.args[0]) not in (fold(irc.nick),fold(self.channel)):
            return ''
        # _account uses server-supplied account-tag or verified current
        # hostmask + account-notify / extended-join state, never nick alone.
        account=self._account(irc,msg)
        if not account or account=='*':
            return ''
        owner_ok=False
        if fold(account)==fold(self.owner_account):
            owner_ok=ircdb.checkCapability(msg.prefix,'owner',ignoreDefaultAllow=True)
        return self.access.role(account,owner_ok)

    def _authorized(self,irc,msg):
        return bool(self._role(irc,msg))

    def _alert(self,irc,text):
        if self._net(irc) and self.channel in irc.state.channels:
            irc.queueMsg(ircmsgs.privmsg(self.channel,clean(text,380)))
    def _event(self,irc,kind,actor,target,channel,reason,status):
        eid=self.store.event(kind,actor,target,channel,reason,status)
        self._alert(irc,f'[ENFORCER #{eid}] {kind} | {target} | {reason} | By: {actor} | {status}')
        if kind in ('SERVER NOTICE','OPERSERV NOTICE'):
            self._result_refresh(irc)
        return eid
    def _result_refresh(self,irc):
        for eid,kind,target in self.results.reconcile():
            self._alert(irc,f'[RESULT #{eid}] {kind} | {target} | confirmed success (notice evidence)')

    def _identity(self,irc,nick):
        prefix=''
        account=''
        try: prefix=irc.state.nickToHostmask(nick)
        except (KeyError,ValueError): pass
        try: account=irc.state.nickToAccount(nick) or ''
        except (KeyError,ValueError): pass
        return dict(nick=nick,account=account,host=prefix.partition('@')[2],prefix=prefix)
    def _protected(self,irc,target):
        target_identity=self._identity(irc,target)
        if self.access.is_staff(target_identity['account']) or self.store.matched('white',**target_identity): return True
        if '@' in target:
            # Prevent a direct mask from matching a known protected user.
            user,host=target.split('@',1)
            if self.store.matched('white',host=host,prefix='*!'+target): return True
            for chan in irc.state.channels.values():
                for nick in chan.users:
                    ident=self._identity(irc,nick)
                    if (self.access.is_staff(ident['account']) or self.store.matched('white',**ident)) and matches('mask','*!'+fold(target),**ident):
                        return True
        return False
    def _ensure_oper(self,irc):
        # Limnoria tracks our own user modes separately from channel state.
        real=irc.getRealIrc() if hasattr(irc,'getRealIrc') else irc
        modes=getattr(real,'userModes',None)
        if modes is None: modes=getattr(real,'umodes',None)
        if modes is not None:
            return 'o' in modes
        # Numeric fallback is reset at each welcome and deoper.
        return self.oper
    def do001(self,irc,msg):
        if self._net(irc):
            self.oper=False
            self.pending.clear()
            if self.store.mode()=='enforce': self.store.set_mode('monitor')
    def do381(self,irc,msg):
        if self._net(irc): self.oper=True
    def doMode(self,irc,msg):
        if not self._net(irc) or len(msg.args)<2 or fold(msg.args[0])!=fold(irc.nick): return
        sign='+'
        for c in msg.args[1]:
            if c in '+-': sign=c
            elif c=='o': self.oper=sign=='+'
        if not self.oper and self.store.mode()=='enforce': self.store.set_mode('monitor')

    def _send(self,irc,kind,actor,target,reason,command,args,*,announce=True):
        if self.engine.stopped() and kind!='AKILL LIST':
            raise ValueError('Emergency stop is active; enforcement dispatch disabled.')
        if not self._ensure_oper(irc): raise ValueError('Bot is not confirmed opered.')
        now=time.monotonic()
        self.last_actions=[t for t in self.last_actions if now-t<60]
        if len(self.last_actions)>=12: raise ValueError('Operator action rate limit reached.')
        if any(CONTROL.search(a) for a in args): raise ValueError('Invalid IRC control characters.')
        wire=ircmsgs.IrcMsg(command=command,args=tuple(args))
        if len(str(wire).encode('utf-8'))>500: raise ValueError('IRC command too long.')
        eid=self.store.event(kind,actor,target,self.channel,reason,'queued (not confirmed)')
        irc.queueMsg(wire)
        self.last_actions.append(now)
        if command=='PRIVMSG' and args[0]=='OperServ' and kind in ('AKILL','UNAKILL','AKILL LIST'):
            self._service_until=now+20
        if announce: self._alert(irc,f'[ENFORCER #{eid}] {kind} | {target} | {reason} | By: {actor} | queued')
        return eid

    def _confirm(self,irc,msg,action,text):
        now=time.monotonic()
        self.pending={k:v for k,v in self.pending.items() if v[0]>now}
        if len(self.pending)>20: raise ValueError('Too many pending requests.')
        token=secrets.token_hex(4)
        self.pending[token]=(now+60,self._account(irc,msg),msg.prefix,action,text)
        irc.reply(f'Confirmation required. In PM within 60s: %enforcer confirm {token}',private=True)

    def _dispatch(self,irc,msg,action,body,confirmed=False):
        role=self._role(irc,msg)
        if not allowed(role,action,body):
            raise ValueError('Your NetworkEnforcer role does not permit this command.')
        actor=self._account(irc,msg)
        args=body.split()
        if CONTROL.search(body) or len(body)>400: raise ValueError('Invalid or oversized input.')
        if action=='confirm':
            if len(args)!=1 or fold(msg.args[0])!=fold(irc.nick): raise ValueError('Confirm from PM.')
            entry=self.pending.pop(args[0],None)
            if not entry or entry[0]<time.monotonic() or entry[1]!=actor or entry[2]!=msg.prefix:
                raise ValueError('Invalid or expired confirmation.')
            return self._dispatch(irc,msg,entry[3],entry[4],True)
        if action=='operator':
            if args==['whoami']:
                return irc.reply(f'Account: {actor} | Enforcer role: {role}',private=True)
            if role!='owner': raise ValueError('Only the owner can manage delegated roles.')
            if not args or args[0]=='list':
                offset=int(args[1]) if len(args)>1 else 0
                if offset<0: raise ValueError('Offset must be nonnegative.')
                rows=self.access.entries(offset)
                return irc.reply(' | '.join(f"account:{r['account']}={r['role']}" for r in rows) or 'No delegated roles.',private=True)
            if len(args)<2: raise ValueError('operator add account:name <role> | remove account:name | info account:name')
            account=account_name(args[1])
            if args[0]=='info':
                return irc.reply(f"account:{account} | role: {self.access.role(account,account==fold(self.owner_account)) or 'none'}",private=True)
            if (args[0]=='add' and len(args)==3) or (args[0]=='remove' and len(args)==2):
                if fold(account)==fold(self.owner_account):raise ValueError('Cannot change owner role.')
                if not confirmed:return self._confirm(irc,msg,action,body)
                if args[0]=='add':self.access.grant(account,args[2],actor)
                elif not self.access.revoke(account):raise ValueError('Account has no delegated role.')
                # Invalidate all pending tokens on any role change; a revoked user cannot replay.
                self.pending.clear()
                self._event(irc,'DELEGATION',actor,account,self.channel,args[0]+(' '+args[2] if len(args)==3 else ''),'applied')
                return irc.reply('Delegated role updated.',private=True)
            raise ValueError('operator add account:name <role> | remove account:name | info account:name')
        if action in ('help',''):
            return irc.reply('Commands: status, mode, whitelist, blacklist, incidents, history, stats, spam, policy, channel, channels, emergency, report, database, topoffenders, operator, review, offenders, action, results, result, kill, kline, unkline, akill, unakill, akilllist, xline, resv, forcejoin, forcepart, wallops, ircd, operserv, nickserv, chanserv, confirm.')
        if action in ('status','operstatus'):
            return irc.reply(f'Version: {self.version} | Mode: {self.store.mode()} | Oper: {self._ensure_oper(irc)} | Alerts: {self.channel} | whitelist: {len(self.store.entries("white"))} | blacklist: {len(self.store.entries("black"))}')
        if action=='mode':
            if len(args)!=1: raise ValueError('mode monitor|paused|enforce')
            if args[0]=='enforce':
                if self.engine.stopped(): raise ValueError('Emergency stop active; resume first.')
                if not self._ensure_oper(irc): raise ValueError('Not opered.')
                if not confirmed: return self._confirm(irc,msg,action,body)
            self.store.set_mode(args[0])
            self._event(irc,'MODE',actor,'network',self.channel,args[0],'applied')
            return irc.reply('Mode: '+args[0])
        if action in ('whitelist','blacklist'):
            kind='white' if action=='whitelist' else 'black'
            if not args: raise ValueError(f'{action} list|add|remove|check')
            sub=args[0].lower()
            if sub=='list':
                entries=self.store.entries(kind)
                offset=int(args[1]) if len(args)>1 else 0
                if offset<0: raise ValueError('Offset must be nonnegative.')
                return irc.reply(' | '.join(f"{r['type']}:{r['value']}" for r in entries[offset:offset+8]) or 'No entries.',private=True)
            if len(args)<2: raise ValueError('An identity is required.')
            typ,val=parse_identity(args[1])
            if sub=='check':
                return irc.reply('Listed.' if any(r['type']==typ and r['value']==val for r in self.store.entries(kind)) else 'Not listed.')
            if sub=='add':
                reason=' '.join(args[2:]) or 'Manual entry'
                self.store.put(kind,typ,val,reason,actor)
            elif sub=='remove':
                if not self.store.remove(kind,typ,val): raise ValueError('Entry not found.')
            else: raise ValueError('Unknown list action.')
            self._event(irc,action.upper(),actor,f'{typ}:{val}',self.channel,sub,'applied')
            return irc.reply('Done.')
        if action in ('incidents','history'):
            target=args[0] if action=='history' and args else None
            rows=self.store.recent(5,target)
            return irc.reply(' | '.join(f"#{r['id']} {r['kind']} {r['target']} [{r['status']}]" for r in rows) or 'No records.',private=True)
        if action=='emergency':
            if args==['stop']:
                self.engine.stop()
                self.pending.clear()
                self._event(irc,'EMERGENCY',actor,'network',self.channel,'Emergency stop','applied')
                return irc.reply('Emergency stop active. Automatic and manual enforcement dispatch blocked.')
            if args==['resume']:
                self.engine.resume()
                self.pending.clear()
                self._event(irc,'EMERGENCY',actor,'network',self.channel,'Resumed in monitor mode','applied')
                return irc.reply('Emergency stop cleared; monitor mode only.')
            if not args or args==['status']:
                return irc.reply(f"Emergency stop: {'ACTIVE' if self.engine.stopped() else 'off'}")
            raise ValueError('emergency stop|resume|status')
        if action=='channel':
            if not args: raise ValueError('channel #channel [monitor|enforce|ignore]')
            if len(args)==1: return irc.reply(f'{args[0]}: {self.engine.channel(args[0])}')
            if len(args)!=2: raise ValueError('channel #channel monitor|enforce|ignore')
            if args[1]=='enforce' and not confirmed: return self._confirm(irc,msg,action,body)
            self.engine.set_channel(*args)
            self._event(irc,'CHANNEL POLICY',actor,args[0],self.channel,args[1],'applied')
            return irc.reply('Channel policy updated.')
        if action=='channels':
            offset=int(args[0]) if args else 0
            if offset<0: raise ValueError('Offset must be nonnegative.')
            rows=self.engine.channels()[offset:offset+10]
            return irc.reply(' | '.join(f"{r['channel']}={r['mode']}" for r in rows) or 'No explicit channel rules; default monitor.')
        if action=='report':
            period=args[0] if args else 'today'
            self._result_refresh(irc)
            total,counts,successes,unknown=self.engine.report(period)
            return irc.reply(f'{period}: {total} records | confirmed actions: {successes} | unconfirmed: {unknown} | '+
                             (' | '.join(f"{r['kind']}={r['n']}" for r in counts) or 'no activity'),private=True)
        if action=='database':
            count=self.store.db.execute('SELECT COUNT(*) FROM incidents').fetchone()[0]
            pending=self.store.db.execute("SELECT COUNT(*) FROM review_queue WHERE decision='pending'").fetchone()[0]
            return irc.reply(f'Database: {self.store.path.stat().st_size} bytes | incidents: {count} | pending reviews: {pending}',private=True)
        if action=='topoffenders':
            return self._dispatch(irc,msg,'offenders',body,confirmed)
        if action=='policy':
            if args==['show']:
                return irc.reply(' | '.join(f'{kind}={self.engine.get_action(kind)}' for kind in CATEGORIES))
            if len(args)==2 and args[0] in CATEGORIES:
                if args[1]=='kill' and not confirmed: return self._confirm(irc,msg,action,body)
                self.engine.set_action(args[0],args[1])
                self._event(irc,'RESPONSE POLICY',actor,args[0],self.channel,args[1],'applied')
                return irc.reply('Response policy updated.')
            if not args or args[0]=='list':
                return irc.reply(' | '.join(f'{key}={self.policy.value(key)}' for key in DEFAULTS))
            if len(args)!=3 or args[0]!='set': raise ValueError('policy list | policy set <key> <number>')
            self.policy.change(args[1],int(args[2]))
            self._event(irc,'POLICY',actor,args[1],self.channel,args[2],'applied')
            return irc.reply('Policy updated.')
        if action=='review':
            if not args or args[0]=='list':
                offset=int(args[1]) if len(args)>1 else 0
                if offset<0: raise ValueError('Offset must be nonnegative.')
                rows=self.policy.pending(offset)
                return irc.reply(' | '.join(f"#{r['incident_id']} {r['nick']} {r['reason']}" for r in rows) or 'No pending reviews.',private=True)
            if len(args)!=2 or args[0] not in ('confirm','dismiss'):
                raise ValueError('review list | review confirm <id> | review dismiss <id>')
            eid=int(args[1].lstrip('#'))
            decision='confirmed' if args[0]=='confirm' else 'dismissed'
            count,added=self.policy.decide(eid,decision,actor)
            self._event(irc,'REVIEW',actor,f'#{eid}',self.channel,decision,'applied')
            if added:
                self._event(irc,'AUTO BLACKLIST',actor,f'#{eid}',self.channel,
                    f'{count} confirmed offense windows; temporary list entry only','applied')
            return irc.reply(f'Review {decision}; offense windows: {count}; blacklist added: {added}',private=True)
        if action=='offenders':
            offset=int(args[0]) if args else 0
            if offset<0: raise ValueError('Offset must be nonnegative.')
            rows=self.policy.offenders(offset)
            return irc.reply(' | '.join(f"{r['identity_type']}:{r['identity_value']}={r['n']}" for r in rows) or 'No confirmed offenders.',private=True)
        if action=='results':
            offset=int(args[0]) if args else 0
            if offset<0: raise ValueError('Offset must be nonnegative.')
            self._result_refresh(irc)
            rows=self.results.recent(offset)
            return irc.reply(' | '.join(f"#{r['id']} {r['kind']} {r['target']} [{r['status']}]" for r in rows) or 'No operator action records.',private=True)
        if action=='result':
            if len(args)!=1: raise ValueError('result <incident-id>')
            self._result_refresh(irc)
            row,evidence=self.results.one(int(args[0].lstrip('#')))
            ids=','.join('#'+str(i) for i in evidence) or 'none'
            return irc.reply(f"#{row['id']} {row['kind']} {row['target']} | {row['status']} | evidence: {ids}",private=True)
        if action=='action':
            if len(args)!=3 or args[0]!='result': raise ValueError('action result <id> success|failed')
            eid=int(args[1].lstrip('#'))
            self.policy.action_result(eid,args[2])
            self._event(irc,'ACTION RESULT',actor,f'#{eid}',self.channel,args[2],'operator-confirmed')
            return irc.reply('Result recorded as operator-confirmed.')
        if action=='spam':
            sub,_,phrase=body.partition(' ')
            phrase=phrase.strip().lower()
            if sub=='list':
                return irc.reply(' | '.join(r['value'] for r in self.store.entries('spam')) or 'No configured spam phrases.',private=True)
            if len(phrase)<4 or len(phrase)>120: raise ValueError('Use a literal phrase of 4–120 characters.')
            if sub=='add': self.store.put('spam','literal',phrase,'Manual spam phrase',actor)
            elif sub=='remove':
                if not self.store.remove('spam','literal',phrase): raise ValueError('Phrase not found.')
            else: raise ValueError('spam list|add|remove <phrase>')
            self._event(irc,'SPAM RULE',actor,'configured literal',self.channel,sub,'applied')
            return irc.reply('Done.')
        if action=='stats':
            rows=self.store.db.execute('SELECT kind,count(*) AS n FROM incidents GROUP BY kind ORDER BY n DESC LIMIT 12')
            return irc.reply(' | '.join(f"{r['kind']}: {r['n']}" for r in rows) or 'No records.')
        if action in ('ircd','operserv','nickserv','chanserv'):
            if fold(msg.args[0])!=fold(irc.nick): raise ValueError('Advanced console is PM-only.')
            if not args or not args[0].isascii() or not args[0].isalpha(): raise ValueError('Specify an IRC command.')
            cmd=args[0].upper()
            forbidden={'PASS','OPER','AUTHENTICATE','WEBIRC','CAP','QUIT','PRIVMSG','NOTICE','RAW','INJECT','IDENTIFY','LOGIN','REGISTER','SETPASS','SENDPASS','RESETPASS','SET','CERT'}
            if cmd in forbidden: raise ValueError('Credential and raw relay commands are not accepted here.')
            if not confirmed: return self._confirm(irc,msg,action,body)
            # Advanced path intentionally does not claim whitelist enforcement for arbitrary commands.
            if action=='ircd':
                # A literal colon starts the one trailing parameter.
                middle,sep,trailing=body.partition(' :')
                words=middle.split()
                params=tuple(words[1:])+((trailing,) if sep else ())
                eid=self._send(irc,cmd,actor,'advanced console','Confirmed raw command; arguments not logged',cmd,params)
            else:
                service={'operserv':'OperServ','nickserv':'NickServ','chanserv':'ChanServ'}[action]
                eid=self._send(irc,service.upper()+':'+cmd,actor,'advanced console','Confirmed service command; arguments not logged','PRIVMSG',(service,body))
            return irc.reply(f'Queued #{eid}; check server/service notices for result.',private=True)
        if action=='kill':
            if len(args)<2 or not NICK.fullmatch(args[0]): raise ValueError('kill <nick> <reason>')
            target=args[0]; reason=' '.join(args[1:])
            if self._protected(irc,target): raise ValueError('Target is protected.')
            eid=self._send(irc,'KILL',actor,target,reason,'KILL',(target,reason))
        elif action in ('kline','akill'):
            if len(args)<3: raise ValueError(f'{action} <target> <minutes or duration> <reason>')
            target,duration=args[:2]; reason=' '.join(args[2:])
            if self._protected(irc,target): raise ValueError('Target is protected.')
            if '/' in target or not (NICK.fullmatch(target) or MASK.fullmatch(target)): raise ValueError('Use a nick or narrow user@host mask.')
            if action=='kline':
                if not MASK.fullmatch(target) or '/' in target: raise ValueError('KLINE requires an explicit user@host mask; no CIDR in this shortcut.')
                if not duration.isdigit() or not 1<=int(duration)<=10080: raise ValueError('KLINE duration: 1–10080 minutes.')
                if not confirmed: return self._confirm(irc,msg,action,body)
                eid=self._send(irc,'KLINE',actor,target,reason,'KLINE',(duration,target,reason))
            else:
                import re
                if not re.fullmatch(r'[1-9][0-9]{0,4}[mhdw]?',duration): raise ValueError('Use a positive duration, e.g. 60 or 1h.')
                if duration.endswith('m'): duration=duration[:-1]
                if not confirmed: return self._confirm(irc,msg,action,body)
                eid=self._send(irc,'AKILL',actor,target,reason,'PRIVMSG',('OperServ',f'AKILL ADD {target} !T {duration} {reason}'))
        elif action in ('unkline','unakill'):
            if len(args)!=1: raise ValueError(f'{action} <mask>')
            if not confirmed: return self._confirm(irc,msg,action,body)
            target=args[0]
            if action=='unkline':
                eid=self._send(irc,'UNKLINE',actor,target,'Manual removal','UNKLINE',(target,))
            else:
                eid=self._send(irc,'UNAKILL',actor,target,'Manual removal','PRIVMSG',('OperServ','AKILL DEL '+target))
        elif action=='akilllist':
            eid=self._send(irc,'AKILL LIST',actor,'OperServ','Manual query','PRIVMSG',('OperServ','AKILL LIST'))
        elif action in ('xline','resv','forcejoin','forcepart','wallops','global'):
            if not body: raise ValueError('Arguments required.')
            if not confirmed: return self._confirm(irc,msg,action,body)
            if action in ('xline','resv','forcejoin','forcepart'):
                if len(args)<2: raise ValueError('Target and argument required.')
                if self._protected(irc,args[0]): raise ValueError('Target is protected.')
                command={'forcejoin':'FORCEJOIN','forcepart':'FORCEPART','xline':'XLINE','resv':'RESV'}[action]
                params=(args[0],' '.join(args[1:]))
                eid=self._send(irc,command,actor,args[0],params[1],command,params)
            elif action=='global':
                eid=self._send(irc,'GLOBAL',actor,'network',body,'PRIVMSG',('OperServ','GLOBAL '+body))
            else:
                eid=self._send(irc,'WALLOPS',actor,'network',body,'WALLOPS',(body,))
        else: raise ValueError('Unknown command. Use %enforcer help.')
        irc.reply(f'Queued #{eid}; server/service confirmation is separate.',private=True)

    def enforcer(self,irc,msg,args,text):
        """[command [arguments]] — manage network enforcement."""
        if not self._authorized(irc,msg): return irc.error('Authorized staff account and #enforcer or PM required.',Raise=False)
        action,_,body=(text or 'help').strip().partition(' ')
        try: self._dispatch(irc,msg,action.lower(),body.strip())
        except (ValueError,KeyError) as exc: irc.error(clean(exc),Raise=False)
        except Exception:
            self.log.error('NetworkEnforcer: command failed (details withheld).')
            irc.error('Command failed. Check local logs.',Raise=False)
    enforcer=wrap(enforcer,[optional('text')])

    def _shortcut(self,irc,msg,action,text):
        if not self._authorized(irc,msg): return irc.error('Authorized staff account and #enforcer or PM required.',Raise=False)
        try: self._dispatch(irc,msg,action,text or '')
        except (ValueError,KeyError) as exc: irc.error(clean(exc),Raise=False)
        except Exception:
            self.log.error('NetworkEnforcer: shortcut failed (details withheld).')
            irc.error('Command failed. Check local logs.',Raise=False)

    def _respond(self,irc,msg,channel,ident,kind,eid):
        action=self.engine.eligible(kind,channel,ident,self._ensure_oper(irc))
        if action=='alert' or not self.engine.rate_ok(action): return
        key=self.policy.identity(ident)
        if not key or not self.detector.permitted(('response',key),period=60): return
        if self._protected(irc,msg.nick): return
        if action=='warn':
            irc.queueMsg(ircmsgs.privmsg(channel,clean(f'{msg.nick}: please stop disruptive activity.',200)))
            self.engine.note(action)
            self._event(irc,'WARNING','policy',msg.nick,channel,f'Incident #{eid}','queued')
        elif action=='kill':
            # Revalidate the exact account/nick/hostmask at the moment of action.
            if not NICK.fullmatch(msg.nick or '') or not ident.get('account'): return
            try:
                if fold(irc.state.nickToHostmask(msg.nick))!=fold(msg.prefix): return
                if fold(self._account(irc,msg))!=fold(ident['account']): return
                if not self._ensure_oper(irc) or self.engine.stopped(): return
                reason=f'NetworkEnforcer {kind}; incident #{eid}'
                self._send(irc,'KILL','policy',msg.nick,reason,'KILL',(msg.nick,reason))
                self.engine.note(action)
            except (ValueError,KeyError):
                self._alert(irc,f'[POLICY] Incident #{eid}: automatic KILL skipped; verification or rate limit.')
            except Exception:
                self.log.error('NetworkEnforcer: policy response failed (details withheld).')

    def doPrivmsg(self,irc,msg):
        if not self._net(irc) or self.store.mode()=='paused' or len(msg.args)!=2: return
        channel,text=msg.args
        if not channel.startswith('#') or fold(channel)==fold(self.channel) or not msg.nick or not msg.host: return
        if fold(msg.nick)==fold(irc.nick) or self.engine.channel(channel)=='ignore': return
        account=self._account(irc,msg)
        identity=dict(nick=msg.nick,account=account,host=msg.host,prefix=msg.prefix)
        if self.access.is_staff(identity['account']) or self.store.matched('white',**identity): return
        key=fold(msg.prefix)
        # A blacklist match is an alert, never sufficient for an automatic ban.
        blocked=self.store.matched('black',**identity)
        crossed=self.policy.crossed(identity,channel,text)
        if crossed and self.detector.permitted(('cross',self.policy.identity(identity)),period=60):
            event=self._event(irc,'CROSS FLOOD','detector',msg.nick,channel,crossed,'observed')
            self.policy.queue(event,identity)
            self._respond(irc,msg,channel,identity,'cross',event)
        detected=self.detector.hit((key,fold(channel)),text)
        spam=any(r['value'] in text.lower() for r in self.store.entries('spam'))
        if spam and self.detector.permitted((key,channel,'spam')):
            event=self._event(irc,'SPAM','detector',msg.nick,channel,'Configured literal matched','observed')
            self.policy.queue(event,identity)
            self._respond(irc,msg,channel,identity,'spam',event)
        if blocked and self.detector.permitted((key,'black')):
            self._event(irc,'BLACKLIST MATCH','detector',msg.nick,channel,blocked['reason'],'observed')
        if not detected or not self.detector.permitted((key,channel,detected)): return
        eid=self._event(irc,'FLOOD','detector',msg.nick,channel,detected,'observed')
        self.policy.queue(eid,identity)
        self._respond(irc,msg,channel,identity,'repeat' if detected=='repeat flood' else 'flood',eid)

    def doJoin(self,irc,msg):
        if not self._net(irc) or self.store.mode()=='paused' or not msg.args or not msg.nick or not msg.host: return
        channel=msg.args[0]
        if not channel.startswith('#') or fold(channel)==fold(self.channel) or fold(msg.nick)==fold(irc.nick): return
        if self.engine.channel(channel)=='ignore': return
        identity=dict(nick=msg.nick,account=self._account(irc,msg),host=msg.host,prefix=msg.prefix)
        if self.access.is_staff(identity['account']) or self.store.matched('white',**identity): return
        key=fold(msg.prefix)
        detected=self.detector.hit(('join',key),'join')
        if detected and self.detector.permitted(('join-alert',key)):
            event=self._event(irc,'JOIN FLOOD','detector',msg.nick,channel,'Repeated observed joins','observed')
            self.policy.queue(event,identity)
            self._respond(irc,msg,channel,identity,'join',event)

    def doNotice(self,irc,msg):
        if not self._net(irc) or self.store.mode()=='paused' or len(msg.args)<2: return
        if (time.monotonic()<self._service_until and fold(msg.nick or '')=='operserv'
                and self.operserv_host and (msg.host or '').lower()==self.operserv_host
                and 'akill' in msg.args[-1].lower()):
            self._event(irc,'OPERSERV NOTICE','service notice','OperServ',self.channel,clean(msg.args[-1],180),'observed (not correlated)')
            return
        # Only server-prefix notices; never trust messages from an ordinary nick.
        if not msg.prefix or '!' in msg.prefix or '@' in msg.prefix or not self.server_suffix or not msg.prefix.lower().endswith(self.server_suffix): return
        body=msg.args[-1]
        lower=body.lower()
        # Accept only the reference-style connecting notice from a trusted server prefix.
        # No IP extraction, host grouping or individual clone scoring.
        if lower.startswith('*** notice -- client connecting:') or lower.startswith('client connecting:'):
            count=self.policy.connect(msg.prefix)
            if count and self.detector.permitted(('connect-burst',msg.prefix),period=60):
                self._event(irc,'CONNECTION BURST','server',msg.prefix,self.channel,
                            f'{count} observed connection notices in 10 seconds','observed')
            return
        if not any(s in lower for s in ('flood','kline','xline','kill','failed oper')): return
        key=(msg.prefix,clean(body,160))
        if self.detector.permitted(('notice',key),period=60):
            self._event(irc,'SERVER NOTICE','server',msg.prefix,self.channel,clean(body,180),'observed')

# Explicit command wrappers; method names are visible to Limnoria dispatch.
def _make_shortcut(name):
    def command(self,irc,msg,args,text):
        return self._shortcut(irc,msg,name,text)
    command.__name__=name
    command.__doc__=f'[arguments] — IRC operator {name} command.'
    return wrap(command,[optional('text')])

for _name in ('operstatus','kill','kline','unkline','akill','unakill','akilllist','xline','resv','forcejoin','forcepart','wallops','global','ircd','operserv','nickserv','chanserv'):
    setattr(NetworkEnforcer,_name,_make_shortcut(_name))

Class=NetworkEnforcer
