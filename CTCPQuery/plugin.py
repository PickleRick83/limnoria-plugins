# -*- coding: utf-8 -*-
"""Direct CTCP VERSION and PING queries for individual IRC nicknames."""

import secrets
import threading
import time
import unicodedata
import uuid

from supybot import callbacks, ircmsgs, ircutils, schedule
from supybot.commands import wrap


TIMEOUT_SECONDS = 10
MAX_REPLY_LENGTH = 300


class CTCPQuery(callbacks.Plugin):
    """Send direct CTCP VERSION and PING requests to individual nicknames."""

    def __init__(self, irc):
        super().__init__(irc)
        self._lock = threading.RLock()
        self._versions = {}
        self._pings = {}

    @staticmethod
    def _valid_target(irc, nick):
        return (
            isinstance(nick, str)
            and ircutils.isNick(nick)
            and not ircutils.strEqual(nick, irc.nick)
        )

    @staticmethod
    def _clean_reply(value):
        """Remove control/formatting characters and limit remote text."""
        cleaned = "".join(
            char for char in value
            if unicodedata.category(char)[0] != "C"
            and char not in ("\x01", "\r", "\n")
        )
        return cleaned.strip()[:MAX_REPLY_LENGTH]

    @staticmethod
    def _cancel_event(event_id):
        try:
            schedule.removeEvent(event_id)
        except KeyError:
            pass

    def _reply(self, request, message):
        """Reply using a fresh proxy and the original command context."""
        callbacks.SimpleProxy(
            request["connection"], request["msg"]
        ).reply(message)

    def _version_timeout(self, request_id):
        with self._lock:
            request = self._versions.pop(request_id, None)
        if request is not None:
            self._reply(
                request,
                "[version] %s :: No CTCP response was received."
                % request["nick"],
            )

    def _ping_timeout(self, request_id):
        with self._lock:
            request = self._pings.pop(request_id, None)
        if request is not None:
            self._reply(
                request,
                "[ping] %s :: No CTCP response was received."
                % request["nick"],
            )

    def version(self, irc, msg, args, nick):
        """
        <nick>
        Requests the CTCP VERSION string from one nickname.
        """
        if not self._valid_target(irc, nick):
            irc.reply("Please provide a valid nickname other than my own.")
            return

        with self._lock:
            for request in self._versions.values():
                if (
                    request["connection"] is irc.getRealIrc()
                    and ircutils.strEqual(request["nick"], nick)
                ):
                    irc.reply(
                        "A CTCP VERSION request to %s is already pending."
                        % nick
                    )
                    return

            request_id = uuid.uuid4().hex
            event_id = "CTCPQuery-version-" + request_id
            request = {
                "connection": irc.getRealIrc(),
                "msg": msg,
                "nick": nick,
                "event": event_id,
            }
            self._versions[request_id] = request
            try:
                schedule.addEvent(
                    lambda rid=request_id: self._version_timeout(rid),
                    time.time() + TIMEOUT_SECONDS,
                    name=event_id,
                )
            except Exception:
                self._versions.pop(request_id, None)
                raise

        try:
            irc.queueMsg(
                ircmsgs.privmsg(nick, "\x01VERSION\x01")
            )
        except Exception:
            with self._lock:
                self._versions.pop(request_id, None)
            self._cancel_event(event_id)
            raise

    version = wrap(version, ["anything"])

    def ping(self, irc, msg, args, nick):
        """
        <nick>
        Measures the round-trip time of a CTCP PING request to one nickname.
        """
        if not self._valid_target(irc, nick):
            irc.reply("Please provide a valid nickname other than my own.")
            return

        request_id = uuid.uuid4().hex
        event_id = "CTCPQuery-ping-" + request_id
        token = secrets.token_hex(12)
        started = time.monotonic()

        with self._lock:
            self._pings[request_id] = {
                "connection": irc.getRealIrc(),
                "msg": msg,
                "nick": nick,
                "token": token,
                "started": started,
                "event": event_id,
            }
            try:
                schedule.addEvent(
                    lambda rid=request_id: self._ping_timeout(rid),
                    time.time() + TIMEOUT_SECONDS,
                    name=event_id,
                )
            except Exception:
                self._pings.pop(request_id, None)
                raise

        try:
            irc.queueMsg(
                ircmsgs.privmsg(
                    nick, "\x01PING %s\x01" % token
                )
            )
        except Exception:
            with self._lock:
                self._pings.pop(request_id, None)
            self._cancel_event(event_id)
            raise

    ping = wrap(ping, ["anything"])

    def doNotice(self, irc, msg):
        """Match direct CTCP replies to requests made on this connection."""
        if not ircmsgs.isCtcp(msg) or len(msg.args) < 2:
            return

        # CTCP replies must be addressed to this bot, not a channel or
        # another client. Ignore malformed CTCP payloads.
        if not ircutils.strEqual(msg.args[0], irc.nick):
            return

        if not isinstance(msg.nick, str):
            return

        payload = msg.args[1][1:-1]
        if not payload:
            return

        parts = payload.split(None, 1)
        command = parts[0].upper()
        if len(parts) != 2:
            return
        reply_text = parts[1]

        if command == "VERSION":
            with self._lock:
                match_id = None
                match = None
                for request_id, request in self._versions.items():
                    if (
                        request["connection"] is irc.getRealIrc()
                        and ircutils.strEqual(request["nick"], msg.nick)
                    ):
                        match_id = request_id
                        match = request
                        break

                if match_id is None:
                    return
                self._versions.pop(match_id, None)

            self._cancel_event(match["event"])
            cleaned = self._clean_reply(reply_text)
            if cleaned:
                self._reply(
                    match,
                    "[version] %s :: %s" % (match["nick"], cleaned),
                )
            else:
                self._reply(
                    match,
                    "[version] %s :: No CTCP response was received."
                    % match["nick"],
                )

        elif command == "PING":
            with self._lock:
                match_id = None
                match = None
                for request_id, request in self._pings.items():
                    if (
                        request["connection"] is irc.getRealIrc()
                        and ircutils.strEqual(request["nick"], msg.nick)
                        and reply_text.isascii()
                        and secrets.compare_digest(
                            request["token"], reply_text
                        )
                    ):
                        match_id = request_id
                        match = request
                        break

                if match_id is None:
                    return
                self._pings.pop(match_id, None)

            self._cancel_event(match["event"])
            elapsed_ms = (time.monotonic() - match["started"]) * 1000
            self._reply(
                match,
                "[ping] %s :: %.1f ms" % (match["nick"], elapsed_ms),
            )

    def die(self):
        """Cancel outstanding requests before unloading the plugin."""
        with self._lock:
            requests = list(self._versions.values())
            requests.extend(self._pings.values())
            self._versions.clear()
            self._pings.clear()

        for request in requests:
            self._cancel_event(request["event"])

        super().die()


Class = CTCPQuery
