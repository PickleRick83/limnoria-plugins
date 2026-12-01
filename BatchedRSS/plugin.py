###
# Copyright (c) 2002-2004, Jeremiah Fincher
# Copyright (c) 2008-2010, James McCoy
# Copyright (c) 2010-2021, Valentin Lorentz
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
#   * Redistributions of source code must retain the above copyright notice,
#     this list of conditions, and the following disclaimer.
#   * Redistributions in binary form must reproduce the above copyright notice,
#     this list of conditions, and the following disclaimer in the
#     documentation and/or other materials provided with the distribution.
#   * Neither the name of the author of this software nor the name of
#     contributors to this software may be used to endorse or promote products
#     derived from this software without specific prior written consent.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED.  IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.
###

import re
import builtins
import os
import sys
import json
import time
import calendar
import types
import string
import random
import socket
import threading
import http.client
import feedparser

import supybot.log as log
import supybot.conf as conf
import supybot.utils as utils
import supybot.world as world
from supybot.commands import *
import supybot.ircdb as ircdb
import supybot.ircmsgs as ircmsgs
import supybot.ircutils as ircutils
import supybot.schedule as schedule
import supybot.registry as registry
import supybot.callbacks as callbacks
from supybot.i18n import PluginInternationalization, internationalizeDocstring
_ = PluginInternationalization('BatchedRSS')

if world.testing:
    INIT_DELAY = 1
else:
    INIT_DELAY = 10

# SystemHalt announcement grouping order. Category names are read from each
# channel's existing announceFormat, so feed configuration remains untouched.
CATEGORY_ORDER = (
    'WORLD', 'WORLD NEWS', 'US NEWS', 'US POLITICS', 'POLITICS',
    'TECHNOLOGY', 'LINUX', 'CYBERSECURITY', 'SCIENCE', 'SCIENCE & SPACE',
    'SPACE', 'ASIA', 'INVESTIGATIONS',
)
CATEGORY_RANK = {name: index for index, name in enumerate(CATEGORY_ORDER)}
SOURCE_COLOR_HEADLINE = '03'  # green
SOURCE_COLOR_URL = '12'       # light blue
STALE_AFTER_SECONDS = 30 * 24 * 60 * 60  # 30 days; informational warning

from urllib.request import ProxyHandler

from .config import register_feed_config

def get_feedName(irc, msg, args, state):
    if irc.isChannel(args[0]):
        state.errorInvalid('feed name', args[0], 'must not be channel names.')
    if not registry.isValidRegistryName(args[0]):
        state.errorInvalid('feed name', args[0],
                           'Feed names must not include spaces.')
    if "." in args[0]:
        state.errorInvalid('feed name', args[0],
                           'Feed names must not include dots.')
    state.args.append(callbacks.canonicalName(args.pop(0)))
addConverter('batchedRssFeedName', get_feedName)

announced_headlines_filename = \
        conf.supybot.directories.data.dirize('BatchedRSS_announced.flat')
pending_announcements_filename = \
        conf.supybot.directories.data.dirize('BatchedRSS_pending_announcements.json')
rotation_filename = \
        conf.supybot.directories.data.dirize('BatchedRSS_source_rotation.json')

# Drain a paced per-channel outbox; feed polling is gated by waitPeriod.
BATCH_TICK_SECONDS = 3
MIN_HEADLINES_PER_SOURCE = 5
CHANNEL_SEND_SPACING_SECONDS = 3.0
MAX_CHANNEL_INFLIGHT = 5
BATCH_EVENT_NAME = 'BatchedRSSRefresh'
# Separate the 16-minute publication cycle from the feed download phase.
# Feed downloads start two minutes before the following publication.
RSS_PREFETCH_LEAD_SECONDS = 120.0
RSS_PUBLISH_WINDOW_SECONDS = 480.0
_RSS_CYCLE_ANCHOR = None
_RSS_FETCH_STARTED_CYCLE = -1
_RSS_FETCH_WORKING = False

# IRC has no standard PRIVMSG success acknowledgement. Keep one RSS message
# in flight per network/channel and watch briefly for an explicit 404 rejection.
DELIVERY_REJECTION_WINDOW = 10.0
DELIVERY_RETRY_BACKOFF = 600.0
CHANNEL_READY_GRACE_SECONDS = 5.0

# Limnoria loads one plugin instance per connected IRC network. These objects
# must therefore be shared process-wide: otherwise each instance could keep
# a stale copy of the outbox/feed database and overwrite another network's work.
_SHARED_STATE_LOCK = threading.RLock()
_SHARED_FEEDS = {}
_SHARED_FEED_NAMES = callbacks.CanonicalNameDict()
_SHARED_FEED_HEALTH = {}
_SHARED_PENDING_ANNOUNCEMENTS = None
_SHARED_RSS_INFLIGHT = {}
_SHARED_RSS_LAST_SENT = {}
_SHARED_RSS_ROTATION = {}
_SHARED_RSS_ROTATION_LOADED = False
_SHARED_RSS_RETRY_AFTER = {}
# Channel names are ready only after their 366 names-sync reply. Store the
# channel-state identity to distinguish rejoins on the same network.
_SHARED_RSS_CHANNEL_SYNC = {}
_SHARED_FEEDS_INITIALIZED = False
_BATCH_REFRESH_LOCK = threading.Lock()
_LAST_BATCH_REFRESH = None
_LAST_FORCEUPDATE = 0.0
_ANNOUNCED_DB_LOCK = threading.Lock()

def only_one_at_once(f):
    lock = threading.Lock()
    def newf(*args, **kwargs):
        if not lock.acquire(blocking=False):
            return False
        try:
            f(*args, **kwargs)
            return True
        finally:
            lock.release()
    return newf

def get_entry_id(entry):
    # in order, try elements to use as unique identifier.
    # http://validator.w3.org/feed/docs/rss2.html#hrelementsOfLtitemgt
    id_elements = ('id', 'link', 'title', 'description')
    for id_element in id_elements:
        try:
            return getattr(entry, id_element)
        except AttributeError:
            pass
    raise ValueError('Feed entry is missing both title and description')

class InvalidFeedUrl(ValueError):
    pass

class Feed:
    __slots__ = ('url', 'name', 'data', 'last_update', 'entries',
            'etag', 'modified', 'initial',
            'lock', 'announced_entries', 'last_exception', 'last_initial')
    def __init__(self, name, url, initial,
            plugin_is_loading=False, announced=None):
        assert name, name
        if not url:
            url = name
        if not utils.web.httpUrlRe.match(url):
            raise InvalidFeedUrl(url)
        self.name = name
        self.url = url
        self.initial = initial
        self.data = None
        # We don't want to fetch feeds right after the plugin is
        # loaded (the bot could be starting, and thus already busy)
        self.last_update = 0
        self.entries = []
        self.etag = None
        self.modified = None
        self.lock = threading.Lock()
        self.announced_entries = announced or \
                utils.structures.TruncatableSet()
        self.last_exception = None
        self.last_initial = initial

    def __repr__(self):
        return 'Feed(%r, %r, %r, <bool>, %r)' % \
                (self.name, self.url, self.initial, self.announced_entries)

    def get_command(self, plugin):
        docstring = format(_("""[<number of headlines>]

        Reports the titles for %s at the RSS feed %u.  If
        <number of headlines> is given, returns only that many headlines.
        RSS feeds are only looked up every supybot.plugins.BatchedRSS.waitPeriod
        seconds, which defaults to 960 (16 minutes)."""), self.name, self.url)
        def f(self2, irc, msg, args):
            args.insert(0, self.name)
            self2.batchedrss(irc, msg, args)
        f = utils.python.changeFunctionName(f, self.name, docstring)
        f = types.MethodType(f, plugin)
        return f

_sort_parameters = {
        'oldestFirst':   (('published_parsed', 'updated_parsed'), False),
        'newestFirst':   (('published_parsed', 'updated_parsed'), True),
        'outdatedFirst': (('updated_parsed', 'published_parsed'), False),
        'updatedFirst':  (('updated_parsed', 'published_parsed'), True),
        }
def _sort_arguments(order):
    (fields, reverse) = _sort_parameters[order]
    def key(entry):
        for field in fields:
            if field in entry:
                return entry[field]
        raise KeyError('No date field in entry.')
    return (key, reverse)

def sort_feed_items(items, order):
    """Return feed items, sorted according to sortFeedItems."""
    if order == 'asInFeed':
        return items
    elif order == 'random':
        random.shuffle(items)
        return items
    (key, reverse) = _sort_arguments(order)
    try:
        sitems = sorted(items, key=key, reverse=reverse)
    except KeyError:
        # feedparser normalizes required timestamp fields in ATOM and RSS
        # to the "published"/"updated" fields. Feeds missing it are unsortable by date.
        return items
    return sitems

def load_announces_db(fd):
    return dict((name, utils.structures.TruncatableSet(entries))
                for (name, entries) in json.load(fd).items())
def save_announces_db(db, fd):
    json.dump(dict((name, list(entries)) for (name, entries) in db), fd)


class BatchedRSS(callbacks.Plugin):
    """
    This plugin is useful both for announcing updates to RSS feeds in a
    channel, and for retrieving the headlines of RSS feeds via command.  Use
    the "add" command to add feeds to this plugin, and use the "announce"
    command to determine what feeds should be announced in a given channel.

    Basic usage
    ^^^^^^^^^^^

    1. Add a feed using
       ``@batchedrss add limnoria https://github.com/progval/Limnoria/tags.atom``.

       * This is RSS feed of Limnoria's stable releases.
       * You can now check the latest news from the feed with ``@limnoria``.

    2. To have new news automatically announced on the channel, use
       ``@batchedrss announce add Limnoria``.

    To add another feed, simply replace limnoria and the address using name
    of the feed and address of the feed. For example, YLE News:

    1. ``@batchedrss add yle http://yle.fi/uutiset/rss/uutiset.rss?osasto=news``
    2. ``@batchedrss announce add yle``

    News on their own lines
    ^^^^^^^^^^^^^^^^^^^^^^^

    If you want the feed topics to be on their own lines instead of being separated by
    the separator which you have configured you can set `reply.onetoone` to False.

    Please first read the help for that configuration variable

    ``@config help reply.onetoone``

    and understand what it says and then you can do

    ``@config reply.onetoone False``

    """
    threaded = True
    def __init__(self, irc):
        self.__parent = super(BatchedRSS, self)
        self.__parent.__init__(irc)

        if world.starting:
            self._init_time = time.time() # To delay loading the feeds
        else:
            self._init_time = 0

        global _SHARED_PENDING_ANNOUNCEMENTS, _SHARED_FEEDS_INITIALIZED
        global _LAST_BATCH_REFRESH
        global _SHARED_RSS_ROTATION_LOADED

        # Limnoria creates one RSS instance per network. Share feed objects,
        # health, and outbox state so both networks use one coordinated queue.
        self.feed_names = _SHARED_FEED_NAMES
        self.feeds = _SHARED_FEEDS
        self._last_forceupdate = 0
        self.feed_health = _SHARED_FEED_HEALTH
        self._pending_lock = _SHARED_STATE_LOCK

        with _SHARED_STATE_LOCK:
            if _SHARED_PENDING_ANNOUNCEMENTS is None:
                _SHARED_PENDING_ANNOUNCEMENTS = self._load_pending_announcements()
            self.pending_announcements = _SHARED_PENDING_ANNOUNCEMENTS
            if not _SHARED_RSS_ROTATION_LOADED:
                try:
                    with open(rotation_filename, encoding='utf-8') as fd:
                        value = json.load(fd)
                        if isinstance(value, dict):
                            _SHARED_RSS_ROTATION.update(value)
                except FileNotFoundError:
                    pass
                except Exception:
                    self.log.exception('Could not read RSS source rotation state.')
                _SHARED_RSS_ROTATION_LOADED = True

            # Load feed definitions and announced IDs once per process. All
            # network-specific plugin instances then reference these same Feed
            # objects, including their ETag and duplicate-tracking state.
            if not _SHARED_FEEDS_INITIALIZED:
                if os.path.isfile(announced_headlines_filename):
                    with open(announced_headlines_filename) as fd:
                        announced = load_announces_db(fd)
                else:
                    announced = {}
                for name in self.registryValue('feeds'):
                    try:
                        url = self.registryValue(registry.join(['feeds', name]))
                    except registry.NonExistentRegistryEntry:
                        self.log.warning(
                            '%s is not a registered feed, removing.', name)
                        continue
                    try:
                        self.register_feed(
                            name, url, True, True, announced.get(name, []))
                    except InvalidFeedUrl:
                        self.log.error('%s is not a valid feed, removing.', name)
                        continue
                _SHARED_FEEDS_INITIALIZED = True

            # A single shared monotonic timestamp gates all per-network timer
            # callbacks, so only one instance starts each 10-minute refresh.
            if _LAST_BATCH_REFRESH is None:
                try:
                    startup_period = max(60, int(self.registryValue('waitPeriod')))
                except (TypeError, ValueError):
                    startup_period = 600
                _LAST_BATCH_REFRESH = time.monotonic() - startup_period

        world.flushers.append(self._flush)
        # Limnoria's scheduler is process-global. Remove any stale event left by
        # a previous plugin instance before registering this instance's event.
        self._batch_event_name = '%s_%s' % (
            BATCH_EVENT_NAME,
            re.sub(r'[^A-Za-z0-9_]', '_', str(getattr(irc, 'network', 'default'))))
        try:
            schedule.removeEvent(self._batch_event_name)
        except KeyError:
            pass
        schedule.addPeriodicEvent(
            self._batch_refresh_tick, BATCH_TICK_SECONDS,
            self._batch_event_name, False)

    def die(self):
        try:
            schedule.removeEvent(self._batch_event_name)
        except KeyError:
            pass
        self._save_pending_announcements()
        self._flush()
        world.flushers.remove(self._flush)
        self.__parent.die()

    def _flush(self):
        # Multiple network instances share this database; serialize writes.
        with _ANNOUNCED_DB_LOCK:
            l = [(f.name, f.announced_entries) for f in self.feeds.values()]
            with utils.file.AtomicFile(announced_headlines_filename, 'w',
                                       backupDir='/dev/null') as fd:
                save_announces_db(l, fd)


    def _load_pending_announcements(self):
        """Load queued, already-formatted announcements after a restart."""
        if not os.path.isfile(pending_announcements_filename):
            return []
        try:
            with open(pending_announcements_filename, encoding='utf-8') as fd:
                pending = json.load(fd)
            if not isinstance(pending, list):
                raise ValueError('pending announcement file is not a list')
            return [item for item in pending
                    if isinstance(item, dict) and
                    builtins.all(key in item for key in (
                        'network', 'channel', 'feed_name', 'entry_id',
                        'category', 'rank', 'formatted', 'created', 'initial'))]
        except Exception as e:
            self.log.error('Could not load RSS pending announcement queue: %s', e)
            return []

    def _save_pending_announcements(self):
        """Atomically persist formatted messages so queued links survive restarts."""
        with self._pending_lock:
            with utils.file.AtomicFile(
                    pending_announcements_filename, 'w',
                    backupDir='/dev/null') as fd:
                json.dump(self.pending_announcements, fd, ensure_ascii=False)

    def _save_rotation(self):
        """Persist the next entry offset for each source in each IRC channel."""
        with utils.file.AtomicFile(rotation_filename, 'w',
                                   backupDir='/dev/null') as fd:
            json.dump(_SHARED_RSS_ROTATION, fd)

    def _batch_refresh_tick(self):
        """Prefetch before each scheduled batch.

        The IRC scheduler only makes quick decisions; downloads run in a
        worker thread. Outbox delivery is allowed only for the first eight
        minutes after a publication boundary, then stays quiet.
        """
        global _RSS_CYCLE_ANCHOR, _RSS_FETCH_STARTED_CYCLE
        global _RSS_FETCH_WORKING

        try:
            period = max(180, int(self.registryValue('waitPeriod')))
        except (TypeError, ValueError):
            period = 960

        now = time.monotonic()
        start_worker = False
        publish = False
        cycle = 0
        with _BATCH_REFRESH_LOCK:
            if _RSS_CYCLE_ANCHOR is None:
                _RSS_CYCLE_ANCHOR = now
                self.log.info(
                    'RSS timing initialized: prefetch at %ss, '
                    'publish at %ss.',
                    period - RSS_PREFETCH_LEAD_SECONDS, period)
            elapsed = max(0.0, now - _RSS_CYCLE_ANCHOR)
            cycle = int(elapsed // period)
            phase = elapsed % period
            prefetch_at = period - RSS_PREFETCH_LEAD_SECONDS

            # One fetch per cycle. Never prepare a second batch while the
            # previous batch remains in the outbox (including 404 retries).
            if (phase >= prefetch_at and
                    _RSS_FETCH_STARTED_CYCLE < cycle and
                    not _RSS_FETCH_WORKING and
                    not builtins.any(self._announcement_network_enabled(item['network'])
                            for item in self.pending_announcements)):
                _RSS_FETCH_STARTED_CYCLE = cycle
                _RSS_FETCH_WORKING = True
                start_worker = True

            # A prefetch belongs to the next cycle. No queue draining before
            # the publication boundary, or after the bounded send window.
            publish = (cycle >= 1 and
                       phase < min(RSS_PUBLISH_WINDOW_SECONDS, period / 2) and
                       not _RSS_FETCH_WORKING)

        if start_worker:
            self.log.info('RSS cycle %s: prefetching subscribed feeds.', cycle)
            def worker():
                global _RSS_FETCH_WORKING
                try:
                    if self.update_feeds(force=True) is False:
                        self.log.warning('RSS cycle %s: fetch busy; retry next cycle.', cycle)
                except Exception:
                    self.log.exception('RSS prefetch failed in cycle %s.', cycle)
                finally:
                    with _BATCH_REFRESH_LOCK:
                        _RSS_FETCH_WORKING = False
            threading.Thread(
                target=worker, name='RSSPrefetch', daemon=True).start()

        if publish:
            self._drain_pending_announcements()

    ##################
    # Feed registering

    def assert_feed_does_not_exist(self, name, url=None):
        if self.isCommandMethod(name):
            s = format(_('I already have a command in this plugin named %s.'),
                    name)
            raise callbacks.Error(s)
        if url:
            feed = self.feeds.get(url)
            if feed and feed.name != feed.url and feed.name in self.feed_names:
                s = format(_('I already have a feed with that URL named %s.'),
                        feed.name)
                raise callbacks.Error(s)

    def register_feed(self, name, url, initial,
            plugin_is_loading, announced=None):
        if name != url:
            # If name == url, then it's an anonymous feed
            self.feed_names[name] = url
        # Shared across network-specific plugin instances.
        self.feeds[url] = Feed(name, url, initial,
                plugin_is_loading, announced)

    def remove_feed(self, name_or_url):
        self.feed_names.pop(name_or_url, None)
        self.feeds.pop(name_or_url, None)
        while True:
            try:
                conf.supybot.plugins.BatchedRSS.feeds().remove(name_or_url)
            except KeyError:
                break
        try:
            conf.supybot.plugins.BatchedRSS.feeds.unregister(name_or_url)
        except (KeyError, registry.NonExistentRegistryEntry):
            pass

    ##################
    # Methods handling

    def isCommandMethod(self, name):
        if not self.__parent.isCommandMethod(name):
            return bool(self.get_feed(name))
        else:
            return True

    def listCommands(self):
        return self.__parent.listCommands(self.feed_names.keys())

    def getCommandMethod(self, command):
        try:
            return self.__parent.getCommandMethod(command)
        except AttributeError:
            return self.get_feed(command[0]).get_command(self)

    def __call__(self, irc, msg):
        # Scheduled batch refreshes replace the old opportunistic per-message
        # polling, ensuring all subscribed feeds are refreshed together.
        self.__parent.__call__(irc, msg)


    ##################
    # Status accessors

    def get_feed(self, name):
        return self.feeds.get(self.feed_names.get(name, name), None)

    def is_expired(self, feed):
        assert feed
        period = self.registryValue('waitPeriod')
        if feed.name != feed.url: # Named feed
            specific_period = self.registryValue('feeds.%s.waitPeriod' % feed.name)
            if specific_period:
                period = specific_period
        event_horizon = time.time() - period
        return feed.last_update < event_horizon

    ###############
    # Feed health

    def _record_feed_health(self, feed, status, detail=''):
        """Record health and log only status transitions."""
        previous = self.feed_health.get(feed.name, {})
        old_status = previous.get('status')
        state = {
            'status': status,
            'detail': str(detail)[:240] if detail else '',
            'checked': time.time(),
            'entries': len(feed.entries or []),
        }
        self.feed_health[feed.name] = state
        if old_status != status:
            if status == 'OK':
                self.log.info('RSS health: %s recovered (%s entries).',
                              feed.name, state['entries'])
            else:
                self.log.warning('RSS health: %s is %s: %s',
                                 feed.name, status,
                                 state['detail'] or 'no details')

    def _health_line(self, feed):
        state = self.feed_health.get(feed.name)
        if not state:
            return '%s: NOT CHECKED' % feed.name
        checked_age = max(0, int(time.time() - state['checked']))
        detail = state.get('detail') or '%s entries' % state.get('entries', 0)
        return '%s: %s (%s; checked %ss ago)' % (
            feed.name, state['status'], detail, checked_age)

    ###############
    # Feed fetching

    @log.firewall
    def update_feed(self, feed, announce=True):
        handlers = []
        if utils.web.proxy():
            handlers.append(ProxyHandler(
                {'http': utils.force(utils.web.proxy())}))
            handlers.append(ProxyHandler(
                {'https': utils.force(utils.web.proxy())}))
        with feed.lock:
            try:
                d = feedparser.parse(feed.url, etag=feed.etag,
                        modified=feed.modified, handlers=handlers)
            except (socket.error, http.client.HTTPException) as e:
                self.log.warning("Network/HTTP error while fetching <%s>: %s",
                                 feed.url, e)
                feed.last_exception = e
                self._record_feed_health(feed, 'DOWN', e)
                return False
            except Exception as e:
                self.log.error("Failed to fetch <%s>: %s", feed.url, e)
                feed.last_exception = e
                self._record_feed_health(feed, 'DOWN', e)
                raise

            status_code = getattr(d, 'status', None)
            if status_code is not None and status_code >= 400:
                detail = 'HTTP %s' % status_code
                feed.last_exception = RuntimeError(detail)
                self._record_feed_health(feed, 'DOWN', detail)
                return False

            if status_code != 304:
                if 'etag' in d:
                    feed.etag = d.etag
                if 'modified' in d:
                    feed.modified = d.modified
                feed.data = d.feed
                feed.entries = d.entries
                feed.last_update = time.time()
                if getattr(d, 'bozo', 0) and hasattr(d, 'bozo_exception'):
                    feed.last_exception = d.bozo_exception
                else:
                    feed.last_exception = None

                if getattr(d, 'bozo', 0) and not d.entries:
                    self._record_feed_health(
                        feed, 'INVALID',
                        getattr(d, 'bozo_exception', 'feed parse error'))
                elif not d.entries:
                    self._record_feed_health(feed, 'EMPTY',
                                             'feed returned no entries')
                else:
                    published = []
                    for entry in d.entries:
                        for field in ('published_parsed', 'updated_parsed'):
                            parsed_time = entry.get(field)
                            if parsed_time:
                                try:
                                    published.append(calendar.timegm(parsed_time))
                                    break
                                except (TypeError, ValueError, OverflowError):
                                    continue
                    if published:
                        age = max(0, int(time.time() - max(published)))
                        if age > STALE_AFTER_SECONDS:
                            self._record_feed_health(
                                feed, 'STALE',
                                'latest article is %s days old' % (age // 86400))
                        else:
                            self._record_feed_health(feed, 'OK')
                    else:
                        self._record_feed_health(
                            feed, 'OK', 'entries present; publication date unavailable')
            else:
                self._record_feed_health(feed, 'OK', 'not modified')

            (initial, feed.initial) = (feed.initial, False)
            feed.last_initial = initial

        if announce:
            self.announce_feed(feed, initial)
        return True

    def update_feed_if_needed(self, feed, announce=True):
        if self.is_expired(feed) and \
                self._init_time + INIT_DELAY < time.time():
            return self.update_feed(feed, announce=announce)
        return False

    def _announcement_network_enabled(self, network):
        networks = self.registryValue('announceNetworks')
        return not networks or builtins.any(name.casefold() == network.casefold() for name in networks)

    @only_one_at_once
    def update_feeds(self, force=False):
        announced_feeds = {}
        for irc in world.ircs:
            if not self._announcement_network_enabled(irc.network):
                continue
            for channel in list(irc.state.channels):
                channel_feed_names = (
                    self.registryValue('announce', channel)
                    | self.registryValue('announce', channel, irc.network))
                for name in channel_feed_names:
                    announced_feeds[name] = (channel, irc.network)

        updated_feeds = []
        for (name, (channel, network)) in announced_feeds.items():
            feed = self.get_feed(name)
            if not feed:
                self.log.warning(
                    'Feed %s is announced in %s@%s, but does not exist. '
                    'Use "batchedrss announce remove %s %s" to remove it from '
                    'announcements.',
                    name, channel, network, channel, name)
                continue
            try:
                if force:
                    updated = self.update_feed(feed, announce=False)
                else:
                    updated = self.update_feed_if_needed(feed, announce=False)
                if updated:
                    updated_feeds.append(feed)
            except Exception:
                self.log.exception('RSS update failed for feed %s.', name)

        # Queue successful fetches for delivery at the publication boundary.
        self.announce_feeds(updated_feeds)
        return True

    def get_new_entries(self, feed):
        """Return unannounced entries without marking them delivered."""
        with feed.lock:
            return [entry for entry in feed.entries
                    if get_entry_id(entry) not in feed.announced_entries]

    def announce_feed(self, feed, initial):
        """Queue one feed using the same persistent batch path as scheduled polls."""
        feed.last_initial = bool(initial)
        self.announce_feeds([feed])

    def _pending_key(self, item):
        return (item['network'], item['channel'], item['feed_name'],
                str(item['entry_id']))

    def announce_feeds(self, feeds):
        """Queue five headlines per healthy source/channel on every feed poll.

        Prefer previously unseen IDs, then rotate through cached articles so
        existing recorded history cannot silence a source indefinitely.
        Each cycle queues at most five per source/channel.
        """
        with self._pending_lock:
            queued = {self._pending_key(item)
                      for item in self.pending_announcements}
            newly_queued_by_feed = {}
            total_by_channel = {}

            for feed in {feed.name: feed for feed in feeds}.values():
                if not feed.entries:
                    continue
                ordered = sort_feed_items(list(feed.entries), 'newestFirst')
                # The feed history may contain articles that were never sent
                # by the old code, so history is used for preference only.
                for irc in world.ircs:
                    if not self._announcement_network_enabled(irc.network):
                        continue
                    for channel in list(irc.state.channels):
                        subscriptions = (
                            self.registryValue('announce', channel)
                            | self.registryValue('announce', channel, irc.network))
                        if feed.name not in subscriptions:
                            continue
                        if not self._channel_is_subscribed(irc, channel):
                            continue

                        limit = int(self.registryValue(
                            'maximumAnnounceHeadlines', channel, irc.network))
                        target = min(MIN_HEADLINES_PER_SOURCE, max(0, limit))
                        if target == 0:
                            continue

                        # Avoid queuing the same entry twice for a channel.
                        available = []
                        seen_ids = set()
                        for entry in ordered:
                            entry_id = str(get_entry_id(entry))
                            key = (irc.network, channel, feed.name, entry_id)
                            if (key in queued or entry_id in seen_ids or
                                    not self.should_send_entry(
                                        irc.network, channel, entry)):
                                continue
                            seen_ids.add(entry_id)
                            available.append(entry)

                        fresh = [entry for entry in available
                                 if get_entry_id(entry) not in feed.announced_entries]
                        selected = fresh[:target]
                        count_remaining = target - len(selected)

                        if count_remaining:
                            # Rotate through older entries on successive polls,
                            # not just the first five every time.
                            selected_ids = {str(get_entry_id(e)) for e in selected}
                            old = [e for e in available
                                   if str(get_entry_id(e)) not in selected_ids]
                            rotation_key = '%s\x1f%s\x1f%s' % (
                                irc.network, channel.lower(), feed.name.lower())
                            offset = int(_SHARED_RSS_ROTATION.get(rotation_key, 0))
                            if old:
                                selection = [old[(offset + i) % len(old)]
                                             for i in range(min(count_remaining, len(old)))]
                                selected.extend(selection)
                                _SHARED_RSS_ROTATION[rotation_key] = (
                                    offset + len(selection)) % len(old)

                        for entry in selected:
                            entry_id = str(get_entry_id(entry))
                            key = (irc.network, channel, feed.name, entry_id)
                            formatted = self.format_entry(
                                irc.network, channel, feed, entry, True)
                            category = self._category_from_formatted(formatted)
                            self.pending_announcements.append({
                                'network': irc.network,
                                'channel': channel,
                                'feed_name': feed.name,
                                'entry_id': entry_id,
                                'category': category,
                                'rank': CATEGORY_RANK.get(
                                    category, len(CATEGORY_RANK)),
                                'formatted': formatted,
                                'created': time.time(),
                                'initial': False,
                            })
                            queued.add(key)
                            newly_queued_by_feed.setdefault(feed.name, []).append(entry_id)
                            channel_key = (irc.network, channel)
                            total_by_channel[channel_key] = (
                                total_by_channel.get(channel_key, 0) + 1)

            # Persist pending messages before advancing history and rotation.
            self._save_pending_announcements()
            self._save_rotation()
            for feed_name, ids in newly_queued_by_feed.items():
                feed = self.get_feed(feed_name)
                if feed is not None:
                    for entry_id in ids:
                        feed.announced_entries.add(entry_id)
                    feed.announced_entries.truncate(10 * len(feed.entries))
            self._flush()

        if total_by_channel:
            self.log.info('RSS source batch queued: %s.', ', '.join(
                '%s@%s=%d headlines' % (channel, network, count)
                for (network, channel), count in sorted(total_by_channel.items())))
        # Prepared headlines remain on disk until the next publish boundary.

    def _channel_is_subscribed(self, irc, channel):
        """Only queue for channels currently known to this IRC connection."""
        return channel in irc.state.channels

    def _category_from_formatted(self, formatted):
        # Strip IRC color/control formatting before parsing the category label.
        plain = ircutils.stripFormatting(formatted)
        match = re.search(r'^\[[^\]]+\]\s*│\s*([^│]+?)\s*│', plain)
        if match:
            return match.group(1).strip().upper()
        return 'OTHER'

    def do366(self, irc, msg):
        """Mark a channel ready only after its NAMES synchronization completes."""
        if len(msg.args) < 2:
            return
        channel = msg.args[1]
        state = irc.state.channels.get(channel)
        if state is None:
            return
        # This method is called for every connected network. Rejoins construct a new
        # ChannelState, so stale readiness from an earlier join won't be reused.
        with self._pending_lock:
            _SHARED_RSS_CHANNEL_SYNC[(irc.network, channel.lower())] = (
                id(state), time.monotonic())

    def _channel_ready_for_rss(self, irc, channel, now):
        """Avoid sending during JOIN/NAMES sync or before +m privileges arrive."""
        state = irc.state.channels.get(channel)
        if state is None:
            return False
        nick = irc.nick
        if nick not in state.users:
            return False
        sync = _SHARED_RSS_CHANNEL_SYNC.get((irc.network, channel.lower()))
        if not sync or sync[0] != id(state):
            return False
        if now - sync[1] < CHANNEL_READY_GRACE_SECONDS:
            return False
        # Channel +m requires operator/halfop/voice to speak. Checking the
        # actual known privileges also handles delayed ChanServ grants.
        if 'm' in state.modes and not state.isVoicePlus(nick):
            return False
        return True

    def _drain_pending_announcements(self):
        """Send at most one message/channel/3 seconds, with in-flight tracking."""
        if not self.pending_announcements:
            return

        now = time.monotonic()
        submitted = 0
        retired = 0
        with self._pending_lock:
            ircs = {irc.network: irc for irc in world.ircs
                    if self._announcement_network_enabled(irc.network)}
            # Track several messages concurrently while preserving the server
            # rejection window. A 404 retains every unretired message for that
            # channel because standard IRC 404 does not identify which one.
            for channel_key, states in list(_SHARED_RSS_INFLIGHT.items()):
                irc = ircs.get(channel_key[0])
                if irc is None or not self._channel_ready_for_rss(
                        irc, channel_key[1], now):
                    _SHARED_RSS_INFLIGHT.pop(channel_key, None)
                    continue
                expired = [state for state in states if
                           now - state['sent_at'] >= DELIVERY_REJECTION_WINDOW]
                if expired:
                    expired_keys = {state['pending_key'] for state in expired}
                    before = len(self.pending_announcements)
                    self.pending_announcements[:] = [item
                        for item in self.pending_announcements
                        if self._pending_key(item) not in expired_keys]
                    retired += before - len(self.pending_announcements)
                states[:] = [state for state in states if state not in expired]
                if not states:
                    _SHARED_RSS_INFLIGHT.pop(channel_key, None)

            in_flight_keys = {
                state['pending_key']
                for states in _SHARED_RSS_INFLIGHT.values()
                for state in states
            }
            ordered = sorted(self.pending_announcements,
                key=lambda item: (item['network'], item['channel'],
                    int(item['rank']), item['feed_name'].lower(),
                    float(item['created'])))
            sent_channels = set()
            retained = []
            for item in ordered:
                channel_key = (item['network'], item['channel'])
                irc = ircs.get(item['network'])
                if irc is None or not self._channel_ready_for_rss(
                        irc, item['channel'], now):
                    retained.append(item)
                    continue
                subscriptions = (self.registryValue('announce', item['channel'])
                    | self.registryValue('announce', item['channel'], item['network']))
                if item['feed_name'] not in subscriptions:
                    continue
                retained.append(item)
                if (channel_key in sent_channels or
                        self._pending_key(item) in in_flight_keys or
                        _SHARED_RSS_RETRY_AFTER.get(channel_key, 0) > now or
                        now - _SHARED_RSS_LAST_SENT.get(channel_key, 0)
                            < CHANNEL_SEND_SPACING_SECONDS):
                    continue
                states = _SHARED_RSS_INFLIGHT.setdefault(channel_key, [])
                if len(states) >= MAX_CHANNEL_INFLIGHT:
                    continue
                state = {'pending_key': self._pending_key(item),
                         'sent_at': now}
                states.append(state)
                try:
                    self._deliver_formatted(irc, item['channel'], item['formatted'])
                except Exception:
                    states.remove(state)
                    if not states:
                        _SHARED_RSS_INFLIGHT.pop(channel_key, None)
                    self.log.exception('Could not queue RSS headline for %s in %s@%s.',
                        item['feed_name'], item['channel'], item['network'])
                    continue
                _SHARED_RSS_LAST_SENT[channel_key] = now
                sent_channels.add(channel_key)
                in_flight_keys.add(self._pending_key(item))
                submitted += 1

            self.pending_announcements[:] = retained
            self._save_pending_announcements()
        if submitted or retired:
            self.log.info('RSS batch: submitted %d headline(s); %d remain buffered; '
                          '%d retired after rejection window.' %
                          (submitted, len(retained), retired))

    def do404(self, irc, msg):
        """Retain all in-flight messages for a channel if an IRC 404 arrives."""
        if len(msg.args) < 2:
            return
        channel = msg.args[1]
        if not irc.isChannel(channel):
            return
        channel_key = (irc.network, channel)
        with self._pending_lock:
            states = _SHARED_RSS_INFLIGHT.pop(channel_key, [])
            if not states:
                return
            _SHARED_RSS_RETRY_AFTER[channel_key] = (
                time.monotonic() + DELIVERY_RETRY_BACKOFF)
            self._save_pending_announcements()
        self.log.warning('IRC rejected RSS delivery to %s@%s (%s); '
                         '%d in-flight headlines retained for retry after %ds.',
                         channel, irc.network, msg.args[-1],
                         len(states), int(DELIVERY_RETRY_BACKOFF))

    #################
    # Entry rendering

    def should_send_entry(self, network, channel, entry):
        whitelist = self.registryValue('keywordWhitelist', channel, network)
        blacklist = self.registryValue('keywordBlacklist', channel, network)

        # fix shadowing by "from supybot.commands import *"
        try:
            all = __builtins__.all
            any = __builtins__.any
        except AttributeError:
            all = __builtins__['all']
            any = __builtins__['any']

        title = getattr(entry, 'title', '')
        description = getattr(entry, 'description', '')

        if whitelist:
            if all(kw not in title and kw not in description
                   for kw in whitelist):
                return False
        if blacklist:
            if any(kw in title or kw in description
                   for kw in blacklist):
                return False
        return True

    _normalize_entry = utils.str.multipleReplacer(
            {'\r': ' ', '\n': ' ', '\x00': ''})
    def format_entry(self, network, channel, feed, entry, is_announce):
        key_name = 'announceFormat' if is_announce else 'format'
        if feed.name in self.registryValue('feeds'):
            specific_key_name = registry.join(['feeds', feed.name, key_name])
            template = self.registryValue(specific_key_name,
                                          channel, network) or \
                    self.registryValue(key_name, channel, network)
        else:
            template = self.registryValue(key_name, channel, network)
        date = entry.get('published_parsed')
        date = utils.str.timestamp(date)
        kwargs = {"feed_%s" % k: v for (k, v) in feed.data.items() if
                  isinstance(v, str)}
        kwargs["feed_name"] = feed.name
        kwargs.update(entry)
        for (key, value) in list(kwargs.items()):
            # First look for plain text
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict) and 'value' in item and \
                            item.get('type') == 'text/plain':
                        value = item['value']
                        break
            # Then look for HTML text or URL
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict) and item.get('type') in \
                            ('text/html', 'application/xhtml+xml'):
                        if 'value' in item:
                            value = utils.web.htmlToText(item['value'])
                        elif 'href' in item:
                            value = item['href']
            # Then fall back to any URL
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict) and 'href' in item:
                        value = item['href']
                        break
            # Finally, as a last resort, use the value as-is
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict) and 'value' in item:
                        value = item['value']
            kwargs[key] = value

        for key in ('summary', 'title'):
            detail = kwargs.get('%s_detail' % key)
            if isinstance(detail, dict) and detail.get('type') in \
                    ('text/html', 'application/xhtml+xml'):
                kwargs[key] = utils.web.htmlToText(detail['value'])

                if 'description' not in kwargs and kwargs[key]:
                    kwargs['description'] = kwargs[key]

        if 'description' not in kwargs and kwargs.get('content'):
            kwargs['description'] = kwargs['content']

        s = string.Template(template).safe_substitute(entry, **kwargs, date=date)
        if is_announce:
            # Stable source colors. The second color is a background
            # used to distinguish sources when foreground colors repeat.
            source_order = [
                "bbcworld", "bbctech", "bbcscience", "reuters",
                "cnn", "guardian", "linuxnews", "phoronix",
                "hackernews", "bleepingcomputer", "arstechnica",
                "techcrunch", "nasa", "krebs", "darkreading",
                "theregister", "hackaday", "sciencedaily",
                "npr", "abcnews", "cbsnews", "nbcnews",
                "pbsnews", "nytus", "nytworld", "aljazeera",
                "apnews", "dwnews", "france24", "skynews",
                "euronews", "abcaustralia", "cbcworld", "scmp",
                "timesindia", "washingtonpost", "wsjworld",
                "politico", "politicotop", "propublica",
                "independent", "latimes", "axios", "timenews",
            ]

            foregrounds = ["00", "08", "09", "11", "13", "15"]
            backgrounds = ["01", "02", "05", "06", "14", "04", "10", "03"]

            category_colors = {
                "WORLD": "07",
                "US NEWS": "04",
                "US POLITICS": "05",
                "POLITICS": "05",
                "TECHNOLOGY": "12",
                "CYBERSECURITY": "06",
                "LINUX": "03",
                "SCIENCE": "10",
                "SPACE": "11",
                "ASIA": "08",
                "INVESTIGATIONS": "13",
                "WORLD NEWS": "07",
                "SCIENCE & SPACE": "10",
            }

            pattern = r'^(\[[^\]]+\])\s*│\s*([^│]+?)\s*│\s*'

            def colorize(match):
                name = feed.name.lower()
                if name in source_order:
                    index = source_order.index(name)
                else:
                    import hashlib
                    index = int(hashlib.sha256(
                        name.encode("utf-8")
                    ).hexdigest(), 16)

                fg = foregrounds[index % len(foregrounds)]
                bg = backgrounds[
                    (index // len(foregrounds)) % len(backgrounds)
                ]

                category = match.group(2).strip().upper()
                category_color = category_colors.get(category, "07")

                return (
                    "\x03" + fg + "," + bg + match.group(1)
                    + "\x0f │ "
                    + "\x03" + category_color + category
                    + "\x0f │ \x03" + SOURCE_COLOR_HEADLINE
                )

            s = re.sub(pattern, colorize, s, count=1)
            # Reset the green headline before the separator and color only URL.
            head, sep, url = s.rpartition(" │ <")
            if sep:
                s = (head + "\x0f │ \x03" + SOURCE_COLOR_URL
                     + "<" + url + "\x0f")
        s = re.sub(r'<(https?://[^>\s]+)>', r'\1', s)
        return self._normalize_entry(s)

    def _deliver_formatted(self, irc, channel, formatted):
        if self.registryValue('notice', channel, irc.network):
            message = ircmsgs.notice(channel, formatted)
        else:
            message = ircmsgs.privmsg(channel, formatted)
        irc.queueMsg(message)

    def announce_entry(self, irc, channel, feed, entry):
        if self.should_send_entry(irc.network, channel, entry):
            formatted = self.format_entry(
                irc.network, channel, feed, entry, True)
            self._deliver_formatted(irc, channel, formatted)


    ##########
    # Commands

    def _subscription_variables(self, channel, network):
        """Return the legacy and network-specific announcement settings."""
        announce = conf.supybot.plugins.BatchedRSS.announce
        return (
            announce.get(channel),
            announce.getSpecific(
                channel=channel, network=network,
                fallback_to_channel=False),
        )

    def _remove_feed_subscriptions(self, name, url=None, channel=None,
                                   network=None):
        """Remove a feed from one channel or all currently joined channels."""
        targets = []
        for ircnet in world.ircs:
            if network is not None and ircnet.network != network:
                continue
            for joined_channel in list(ircnet.state.channels):
                if channel is not None and joined_channel != channel:
                    continue
                targets.append((joined_channel, ircnet.network))

        removed = 0
        for joined_channel, netname in targets:
            for variable in self._subscription_variables(
                    joined_channel, netname):
                names = variable()
                before = len(names)
                names.discard(name)
                if url:
                    names.discard(url)
                if len(names) != before:
                    variable.setValue(names)
                    removed += before - len(names)
        return removed

    @internationalizeDocstring
    def addfeed(self, irc, msg, args, channel, name, category, url):
        """<name> <category> <url>

        Registers a feed, gives it the standard SystemHalt announcement
        format, and subscribes it to the channel where this command is used.
        Use underscores for category names containing spaces, for example
        US_NEWS or SCIENCE_AND_SPACE.
        """
        if not msg.channel or not ircutils.strEqual(channel, msg.channel):
            irc.error(
                'Use this command inside the channel that should receive the feed.',
                Raise=True)
        name = name.lower()
        category = category.replace('_', ' ').upper()
        if category == 'SCIENCE AND SPACE':
            category = 'SCIENCE & SPACE'
        self.assert_feed_does_not_exist(name, url)

        register_feed_config(name, url)
        self.register_feed(name, url, True, False)

        # One reusable format: the formatter handles all colors automatically.
        label = name.replace('_', ' ').upper()
        template = '[%s] │ %s │ $title │ <$link>' % (label, category)
        self.registryValue('feeds.%s.announceFormat' % name,
                           value=False).setValue(template)

        announce = conf.supybot.plugins.BatchedRSS.announce
        variable = announce.getSpecific(
            channel=channel, network=irc.network,
            fallback_to_channel=False)
        subscriptions = variable()
        subscriptions.add(name)
        variable.setValue(subscriptions)

        irc.reply(
            'Added %s (%s) and subscribed it to %s on %s. '
            'The feed will be checked by the normal refresh cycle.' %
            (name, category, channel, irc.network))

    addfeed = wrap(addfeed, [('checkChannelCapability', 'op'),
                              'batchedRssFeedName', 'something', 'url'])

    @internationalizeDocstring
    def removefeed(self, irc, msg, args, channel, name, scope=None):
        """<name> [all]

        Without 'all', removes the feed from the channel where this command
        is used but keeps its registration for other channels. With 'all',
        requires the bot owner and removes it from every joined channel and deletes its
        registration.
        """
        name = name.lower()
        feed = self.get_feed(name)
        if not feed:
            irc.error('Unknown RSS feed: %s' % name, Raise=True)

        if scope and scope.lower() != 'all':
            irc.error("The optional scope must be 'all'.", Raise=True)

        if scope and scope.lower() == 'all':
            if not ircdb.checkCapability(msg.prefix, 'owner', ignoreDefaultAllow=True):
                irc.error('Only the bot owner can remove a feed from all channels.', Raise=True)
            removed = self._remove_feed_subscriptions(name, feed.url)
            if feed.name != name:
                removed += self._remove_feed_subscriptions(feed.name, feed.url)
            self.remove_feed(feed.url)
            self.remove_feed(name)
            self.feed_health.pop(feed.name, None)
            irc.reply(
                'Deleted %s and removed %d subscription(s) from joined channels.' %
                (name, removed))
            return

        if not msg.channel or not ircutils.strEqual(channel, msg.channel):
            irc.error(
                'Use this command inside the channel from which the feed should be removed.',
                Raise=True)

        removed = self._remove_feed_subscriptions(
            name, feed.url, channel=channel, network=irc.network)
        if feed.name != name:
            removed += self._remove_feed_subscriptions(
                feed.name, feed.url, channel=channel, network=irc.network)
        if not removed:
            irc.reply('%s is not subscribed in %s on %s.' %
                      (name, channel, irc.network))
        else:
            irc.reply(
                'Removed %s from %s on %s. Its feed registration was kept.' %
                (name, channel, irc.network))

    removefeed = wrap(removefeed, [('checkChannelCapability', 'op'),
                                 'batchedRssFeedName', optional('something')])

    @internationalizeDocstring
    def feedlist(self, irc, msg, args):
        """takes no arguments

        Lists feeds subscribed to the channel where this command is used.
        """
        channel = msg.channel
        if not channel or not channel.startswith(('#', '&', '+', '!')):
            irc.error('Use this command inside a channel.', Raise=True)
        subscriptions = (
            self.registryValue('announce', channel)
            | self.registryValue('announce', channel, irc.network)
        )
        if not subscriptions:
            irc.reply('No RSS feeds are subscribed to this channel.')
            return
        irc.replies(sorted(subscriptions, key=str.lower))

    feedlist = wrap(feedlist, [])

    @internationalizeDocstring
    def add(self, irc, msg, args, name, url):
        """<name> <url>

        Adds a command to this plugin that will look up the RSS feed at the
        given URL.
        """
        self.assert_feed_does_not_exist(name, url)
        register_feed_config(name, url)
        self.register_feed(name, url, True, False)
        irc.replySuccess()
    add = wrap(add, ['batchedRssFeedName', 'url'])

    @internationalizeDocstring
    def remove(self, irc, msg, args, name):
        """<name>

        Removes the command for looking up RSS feeds at <name> from
        this plugin.
        """
        feed = self.get_feed(name)
        if not feed:
            irc.error(_('That\'s not a valid RSS feed command name.'))
            return

        # If the feed was first created "anonymously", eg. with
        # `@batchedrss announce add http://example.org/rss`, then as a named feed
        # with `@batchedrss add example http://example.org/rss`,
        # `self.get_feed(name)` above gets only one of them; so let's
        # remove the aliased name or URL from the feed names too,
        # or we would have a dangling entry here.
        self._remove_feed_subscriptions(name, feed.url)
        if feed.name != name:
            self._remove_feed_subscriptions(feed.name, feed.url)
        self.remove_feed(feed.url)
        self.remove_feed(name)
        self.feed_health.pop(feed.name, None)
        assert self.get_feed(name) is None

        irc.replySuccess()
    remove = wrap(remove, ['batchedRssFeedName'])

    class announce(callbacks.Commands):
        @internationalizeDocstring
        def list(self, irc, msg, args, channel):
            """[<channel>]

            Returns the list of feeds announced in <channel>.  <channel> is
            only necessary if the message isn't sent in the channel itself.
            """
            announce = conf.supybot.plugins.BatchedRSS.announce
            channel_feeds = announce.getSpecific(channel=channel)() \
                | announce.getSpecific(channel=channel, network=irc.network)()
            feeds = format('%L', set(channel_feeds)) # set() to deduplicate
            irc.reply(feeds or _('I am currently not announcing any feeds.'))
        list = wrap(list, ['channel',])

        @internationalizeDocstring
        def add(self, irc, msg, args, channel, feeds):
            """[<channel>] <name|url> [<name|url> ...]

            Adds the list of feeds to the current list of announced feeds in
            <channel>.  Valid feeds include the names of registered feeds as
            well as URLs for RSS feeds.  <channel> is only necessary if the
            message isn't sent in the channel itself.
            """
            plugin = irc.getCallback('BatchedRSS')
            invalid_feeds = [x for x in feeds if not plugin.get_feed(x)
                             and not utils.web.urlRe.match(x)]
            if invalid_feeds:
                irc.error(format(_('These feeds are unknown: %L'),
                    invalid_feeds), Raise=True)
            announce = conf.supybot.plugins.BatchedRSS.announce
            S = announce.getSpecific(channel=channel, network=irc.network)()
            for name in feeds:
                S.add(name)
            announce.getSpecific(channel=channel, network=irc.network,
                                 fallback_to_channel=False).setValue(S)
            irc.replySuccess()
            for name in feeds:
                feed = plugin.get_feed(name)
                if not feed:
                    register_feed_config(name, name)
                    plugin.register_feed(name, name, True, False)
                    feed = plugin.get_feed(name)
                plugin.announce_feed(feed, True)
        add = wrap(add, [('checkChannelCapability', 'op'),
                         many(first('url', 'batchedRssFeedName'))])

        @internationalizeDocstring
        def remove(self, irc, msg, args, channel, feeds):
            """[<channel>] <name|url> [<name|url> ...]

            Removes the list of feeds from the current list of announced feeds
            in <channel>.  Valid feeds include the names of registered feeds as
            well as URLs for RSS feeds.  <channel> is only necessary if the
            message isn't sent in the channel itself.
            """
            announce = conf.supybot.plugins.BatchedRSS.announce

            def remove_from_var(var):
                S = var()
                for feed in feeds:
                    S.discard(feed)
                var.setValue(S)

            remove_from_var(announce.get(channel))
            remove_from_var(announce.getSpecific(
                channel=channel, network=irc.network, fallback_to_channel=False))

            irc.replySuccess()
        remove = wrap(remove, [('checkChannelCapability', 'op'),
                               many(first('url', 'batchedRssFeedName'))])

        @internationalizeDocstring
        def channels(self, irc, msg, args, feed):
            """<name|url>

            Returns a list of channels that the given feed name or URL is being
            announced to.
            """
            plugin = irc.getCallback('BatchedRSS')
            if not plugin.get_feed(feed):
                irc.error(_("Unknown feed %s" % feed), Raise=True)

            channels = []
            for ircnet in world.ircs:
                for channel in list(ircnet.state.channels):
                    if feed in plugin.registryValue('announce', channel, ircnet.network):
                        channels.append(ircnet.network + channel)

            if channels:
                irc.reply(format("%s is announced to %L.", feed, channels))
            else:
                irc.reply("%s is not announced to any channels." % feed)

        channels = wrap(channels, ['batchedRssFeedName'])

    @internationalizeDocstring
    def batchedrss(self, irc, msg, args, optlist, url, n):
        """[--random] <name|url> [<number of headlines>]

        Gets the title components of the given RSS feed.
        If <number of headlines> is given, return only that many headlines.
        Use --random flag for random sorting of entries.
        """
        self.log.debug('Fetching %u', url)
        try:
            feed = self.get_feed(url)
            if not feed:
                feed = Feed(url, url, True)
        except InvalidFeedUrl:
            irc.error('%s is not a valid feed URL or name.' % url, Raise=True)
        channel = msg.channel
        self.update_feed_if_needed(feed)
        entries = feed.entries
        if not entries:
            s = _('Couldn\'t get RSS feed.')
            # If we got a soft parsing exception on our last run, show the error.
            if feed.last_exception is not None:
                s += _(' Parser error: ')
                s += str(feed.last_exception)
            irc.error(s)
            return
        entries = list(filter(lambda e:self.should_send_entry(irc.network, channel, e),
                              feed.entries))
        order = 'newestFirst'
        if 'random' in (k for k,v in optlist):
            order = 'random'
        entries = sort_feed_items(entries, order)
        n = n or self.registryValue('defaultNumberOfHeadlines', channel, irc.network)
        entries = entries[:n]
        entries = sort_feed_items(entries, self.registryValue('sortFeedItems'))
        headlines = map(lambda e:self.format_entry(irc.network, channel, feed, e, False),
                        entries)
        sep = self.registryValue('headlineSeparator', channel, irc.network)
        irc.replies(headlines, joiner=sep)
    batchedrss = wrap(batchedrss, [getopts({ 'random': '', }),
                     first('url', 'batchedRssFeedName'),
                     additional('int')])

    @internationalizeDocstring
    def health(self, irc, msg, args, name=None):
        """[<feed name>]

        Shows the health status of all configured feeds or one named feed.
        Health is assessed during the normal RSS refresh cycle.
        """
        if name:
            feed = self.get_feed(name)
            if not feed:
                irc.error('Unknown RSS feed: %s' % name, Raise=True)
            irc.reply(self._health_line(feed))
            return

        lines = [self._health_line(feed)
                 for feed in sorted(self.feeds.values(),
                                    key=lambda item: item.name.lower())]
        if not lines:
            irc.reply('No RSS feeds are configured.')
        else:
            irc.replies(lines)

    health = wrap(health, [optional('batchedRssFeedName')])

    @internationalizeDocstring
    def forceupdate(self, irc, msg, args):
        """takes no arguments

        Forces an immediate refresh of announced RSS feeds.
        Owner only; limited to once every five minutes.
        """
        global _LAST_FORCEUPDATE, _LAST_BATCH_REFRESH
        now = time.monotonic()
        with _BATCH_REFRESH_LOCK:
            remaining = 300 - (now - _LAST_FORCEUPDATE)
            if remaining > 0:
                irc.error("Please wait %d seconds before refreshing again." %
                          int(remaining + 1))
                return
            _LAST_FORCEUPDATE = now
            _LAST_BATCH_REFRESH = now

        if not self.update_feeds(force=True):
            with _BATCH_REFRESH_LOCK:
                _LAST_FORCEUPDATE = 0
                _LAST_BATCH_REFRESH = 0
            irc.error("An RSS refresh is already running.")
            return
        irc.reply("RSS refresh completed. New headlines have been queued "
                  "for subscribed channels.")

    forceupdate = wrap(forceupdate, ['owner'])

    @internationalizeDocstring
    def info(self, irc, msg, args, url):
        """<url|feed>

        Returns information from the given RSS feed, namely the title,
        URL, description, and last update date, if available.
        """
        try:
            url = self.registryValue('feeds.%s' % url)
        except registry.NonExistentRegistryEntry:
            pass
        feed = self.get_feed(url)
        if not feed:
            feed = Feed(url, url, True)
        self.update_feed_if_needed(feed)
        info = feed.data
        if not info:
            irc.error(_('I couldn\'t retrieve that RSS feed.'))
            return
        # check the 'modified_parsed' key, if it's there, convert it here first
        if 'modified' in info:
            seconds = time.mktime(info['modified_parsed'])
            now = time.mktime(time.gmtime())
            when = utils.timeElapsed(now - seconds) + ' ago'
        else:
            when = _('time unavailable')
        title = info.get('title', _('unavailable'))
        desc = info.get('description', _('unavailable'))
        link = info.get('link', _('unavailable'))
        # The rest of the entries are all available in the channel key
        response = format(_('Title: %s;  URL: %u;  '
                          'Description: %s;  Last updated: %s.'),
                          title, link, desc, when)
        irc.reply(utils.str.normalizeWhitespace(response))
    info = wrap(info, [first('url', 'batchedRssFeedName')])
BatchedRSS = internationalizeDocstring(BatchedRSS)

Class = BatchedRSS

# vim:set shiftwidth=4 softtabstop=4 expandtab textwidth=79:
