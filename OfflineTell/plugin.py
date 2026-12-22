"""Durable, network-scoped offline messages for Limnoria."""
import hashlib
import os
from pathlib import Path
import sqlite3
import time
from threading import RLock
from supybot import callbacks, conf, ircmsgs, ircutils
from supybot.commands import wrap


def fold(irc, value):
    mapping = irc.state.supported.get('casemapping', 'rfc1459').lower()
    if mapping == 'strict-rfc1459':
        return value.lower().translate(str.maketrans('[]\\', '{}|'))
    return ircutils.toLower(value, 'rfc1459' if mapping == 'rfc1459' else 'ascii')


def owner(irc, msg):
    # Bind cancellation to the original sender, not just a reused nickname.
    return hashlib.sha256((irc.network + '|' + fold(irc, msg.prefix)).encode()).hexdigest()


def age(seconds):
    for unit, size in [('d', 86400), ('h', 3600), ('m', 60)]:
        if seconds >= size:
            return '%d%s ago' % (seconds // size, unit)
    return 'just now'


class OfflineTell(callbacks.Plugin):
    """Leave a nickname a NOTICE with tell, or a public channel memo with tellhere."""
    threaded = False

    def __init__(self, irc):
        super().__init__(irc)
        self.lock = RLock()
        path = Path(conf.supybot.directories.data.dirize('OfflineTell.sqlite3'))
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.executescript("""
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS memos(
                id INTEGER PRIMARY KEY AUTOINCREMENT, net TEXT, target TEXT,
                channel TEXT, sender TEXT, owner TEXT, sent INTEGER,
                expires INTEGER, body TEXT);
            CREATE INDEX IF NOT EXISTS inbox ON memos(net,target);
            CREATE INDEX IF NOT EXISTS outbox ON memos(net,owner);
            CREATE INDEX IF NOT EXISTS expiry ON memos(expires);
            CREATE TABLE IF NOT EXISTS limits(net TEXT, owner TEXT, sent INTEGER);
            CREATE INDEX IF NOT EXISTS frequency ON limits(sent);
        """)
        self._last_clean = 0
        with self.db:
            self._clean(int(time.time()))

    def die(self):
        with self.lock:
            self.db.close()
        super().die()

    def _clean(self, now):
        self.db.execute('DELETE FROM memos WHERE expires<=?', (now,))
        self.db.execute('DELETE FROM limits WHERE sent<=?', (now - 60,))
        self._last_clean = now

    def _save(self, irc, msg, nick, text, public):
        if not ircutils.isUserHostmask(msg.prefix):
            return
        if not ircutils.isNick(nick, strictRfc=True) or not irc.isNick(nick) or len(nick) > 48 or not nick.isprintable():
            irc.error('Use one exact IRC nickname.', private=True)
            return
        target = fold(irc, nick)
        if target in (fold(irc, irc.nick), fold(irc, msg.nick)):
            irc.error('Choose another recipient.', private=True)
            return
        if public and (not irc.isChannel(msg.args[0]) or
                       not self.registryValue('allowPublic', msg.args[0], irc.network)):
            irc.error('Public memos need an enabled channel. Use tell for NOTICE.', private=True)
            return
        if not text.strip() or not text.isprintable() or len(text.encode('utf8')) > 240:
            irc.error('Use 1–240 UTF-8 bytes of plain text without formatting.', private=True)
            return
        net, sender = irc.network, owner(irc, msg)
        channel = fold(irc, msg.args[0]) if public else ''
        now = int(time.time())
        expires = now + min(365, self.registryValue('expiryDays')) * 86400
        with self.lock, self.db:
            self._clean(now)
            def count(sql, params):
                return self.db.execute('SELECT count(*) FROM ' + sql, params).fetchone()[0]
            if count('limits WHERE net=? AND owner=?', (net, sender)) >= 5:
                result = 'Five memos per minute. Try again later.'
            elif count('memos WHERE net=? AND target=?', (net, target)) >= 5:
                result = 'That inbox is full.'
            elif count('memos WHERE net=? AND owner=?', (net, sender)) >= 20 or count('memos', ()) >= 5000:
                result = 'Pending memo limit reached. Try again later.'
            else:
                ident = self.db.execute(
                    'INSERT INTO memos(net,target,channel,sender,owner,sent,expires,body) VALUES(?,?,?,?,?,?,?,?)',
                    (net, target, channel, msg.nick, sender, now, expires, text)).lastrowid
                self.db.execute('INSERT INTO limits VALUES(?,?,?)', (net, sender, now))
                route = 'publicly in '+msg.args[0] if public else 'by NOTICE'
                result = 'Memo #%d queued for %s %s. Cancel with untell %d.' % (ident, nick, route, ident)
        irc.reply(result, private=True)

    def tell(self, irc, msg, args, nick, text):
        """<nick> <message>

        Leave a NOTICE for the next person seen using that nick on this network.
        Use a private message to the bot to avoid posting the request publicly.
        """
        self._save(irc, msg, nick, text, False)
    tell = wrap(tell, ['something', 'text'])

    def tellhere(self, irc, msg, args, nick, text):
        """<nick> <message>

        Deliver publicly in this channel when the nick joins or speaks here.
        """
        self._save(irc, msg, nick, text, True)
    tellhere = wrap(tellhere, ['something', 'text'])

    def untell(self, irc, msg, args, ident):
        """<memo number>

        Cancel your own pending memo using its number and original IRC identity.
        """
        if not 0 < ident < 2**63:
            irc.error('Invalid memo number.', private=True)
            return
        with self.lock, self.db:
            changed = self.db.execute('DELETE FROM memos WHERE net=? AND owner=? AND id=? AND expires>?',
                                      (irc.network, owner(irc,msg), ident, int(time.time()))).rowcount
        irc.reply('Memo cancelled.' if changed else 'No matching pending memo of yours.', private=True)
    untell = wrap(untell, ['nonNegativeInt'])

    def _deliver(self, irc, msg, destination):
        if (not ircutils.isUserHostmask(msg.prefix) or
                fold(irc, msg.nick) == fold(irc, irc.nick)):
            return
        channel = fold(irc, destination) if irc.isChannel(destination) else ''
        now = int(time.time())
        with self.lock, self.db:
            if now - self._last_clean >= 3600:
                self._clean(now)
            rows = self.db.execute("""
                SELECT id,channel,sender,sent,body FROM memos
                WHERE net=? AND target=? AND (channel='' OR channel=?) AND expires>?
                ORDER BY id LIMIT 5""", (irc.network, fold(irc,msg.nick), channel, now)).fetchall()
            for ident, origin, sender, sent, text in rows:
                body = 'Memo #%d from %s (%s): %s' % (ident, sender, age(now-sent), text)
                if origin and self.registryValue('allowPublic', destination, irc.network):
                    out = ircmsgs.privmsg(destination, msg.nick + ': ' + body)
                else:
                    out = ircmsgs.notice(msg.nick, body)
                if irc.queueMsg(out) is False:
                    break
                self.db.execute('DELETE FROM memos WHERE id=?', (ident,))

    def doPrivmsg(self, irc, msg):
        if len(msg.args) >= 2 and (not ircmsgs.isCtcp(msg) or ircmsgs.isAction(msg)):
            self._deliver(irc, msg, msg.args[0])

    def doJoin(self, irc, msg):
        if self.registryValue('onJoin') and msg.args:
            for ch in msg.args[0].split(','):
                if irc.isChannel(ch):
                    self._deliver(irc, msg, ch)


Class = OfflineTell
