"""One-shot automatic OPER after SASL and verified TLS on a configured network."""
from pathlib import Path
import os
import stat
from supybot import callbacks, conf, ircmsgs

class AutoOper(callbacks.Plugin):
    threaded=False
    version='1.0.0'

    def __init__(self,irc):
        super().__init__(irc)
        self.network=self.registryValue('network').strip().lower()
        self.opername=self.registryValue('operName').strip()
        self.expected=self.registryValue('expectedNick').strip()
        self.credential=self.registryValue('credentialFile').strip()
        self.channel=self.registryValue('alertChannel').strip()
        self.pending=False
        self.confirmed=False
        self.announced=False

    def _network(self,irc):
        return bool(self.network and irc.network.lower()==self.network)

    def do001(self,irc,msg):
        if not self._network(irc):return
        self.pending=self.confirmed=self.announced=False
        if not (self.opername and self.expected and self.credential) or irc.nick.lower()!=self.expected.lower():
            self.log.warning('AutoOper: configuration incomplete or unexpected nick.')
            return
        if any(c.isspace() or ord(c)<32 or ord(c)==127 for c in self.opername):
            self.log.warning('AutoOper: invalid operator login name.')
            return
        if not getattr(irc,'sasl_authenticated',False):
            self.log.warning('AutoOper: SASL authentication required.')
            return
        # Require configured TLS and certificate validation; no credential is read on failure.
        try:
            ssl_enabled=conf.supybot.networks.get(irc.network).ssl()
        except Exception:
            self.log.warning('AutoOper: unable to verify network TLS setting.')
            return
        if not ssl_enabled or not conf.supybot.protocols.ssl.verifyCertificates():
            self.log.warning('AutoOper: verified TLS required.')
            return
        if str(conf.supybot.log.level).upper() not in ('INFO','WARNING','ERROR','CRITICAL'):
            self.log.warning('AutoOper: unsafe logging level.')
            return
        fd=None
        try:
            fd=os.open(self.credential,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode)!=0o600 or st.st_uid!=os.getuid() or st.st_size>512:
                raise ValueError('Invalid credential file.')
            with os.fdopen(fd,'r',encoding='utf-8') as f:
                fd=None
                password=f.read(513).rstrip('\n')
            if not password or any(c in password for c in '\r\n\0'):
                raise ValueError('Invalid credential.')
            wire=ircmsgs.IrcMsg(command='OPER',args=(self.opername,password))
            if len(str(wire).encode('utf-8'))>500:
                raise ValueError('Credential too long.')
            self.pending=True
            irc.queueMsg(wire)
            self.log.info('AutoOper: Authentication requested.')
        except Exception:
            self.pending=False
            self.log.error('AutoOper: Authentication request failed (details withheld).')
        finally:
            if fd is not None:os.close(fd)

    def do381(self,irc,msg):
        if self._network(irc) and self.pending:
            self.pending=False
            self.confirmed=True
            self.log.info('AutoOper: Global operator authentication successful.')
            self._announce(irc)

    def do464(self,irc,msg):self._failure(irc)
    def do491(self,irc,msg):self._failure(irc)
    def _failure(self,irc):
        if self._network(irc) and self.pending:
            self.pending=self.confirmed=False
            self.log.error('AutoOper: Operator authentication rejected.')

    def doMode(self,irc,msg):
        if not self._network(irc) or len(msg.args)<2 or msg.args[0].lower()!=irc.nick.lower():return
        sign='+'
        for char in msg.args[1]:
            if char in '+-':sign=char
            elif char=='o' and sign=='-':self.confirmed=self.announced=False

    def doJoin(self,irc,msg):
        if self._network(irc) and msg.nick.lower()==irc.nick.lower():self._announce(irc)

    def _announce(self,irc):
        if self.confirmed and not self.announced and self.channel and self.channel in irc.state.channels:
            irc.queueMsg(ircmsgs.privmsg(self.channel,'[SYSTEM] Automatic IRC operator authentication successful.'))
            self.announced=True

Class=AutoOper
