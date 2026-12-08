"""Daily historical events, bundled for offline use."""
from datetime import date
import json
import re
from pathlib import Path

from supybot import callbacks
from supybot.commands import optional, wrap


MONTHS = ('January February March April May June July August September October '
          'November December').split()
MONTH_NUMBERS = {name.lower(): i for i, name in enumerate(MONTHS, 1)}


class HistoryNow(callbacks.Plugin):
    """Show concise, attributed historical events for a calendar date."""
    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._events = None

    def _load(self):
        if self._events is None:
            with Path(__file__).with_name('events.json').open(encoding='utf-8') as stream:
                self._events = json.load(stream)
        return self._events

    @staticmethod
    def _date(args):
        if not args:
            today = date.today()
            return today.month, today.day, MONTHS[today.month - 1], True
        if len(args) == 1:
            token = args[0]
            match = re.fullmatch(r'(\d{1,2})[-/](\d{1,2})', token)
            if match:
                month, day = map(int, match.groups())
            else:
                raise ValueError('Use !history, !history MM-DD, or !history Month Day.')
        elif len(args) == 2:
            if args[0].lower() in MONTH_NUMBERS:
                month, day = MONTH_NUMBERS[args[0].lower()], int(args[1])
            elif args[1].lower() in MONTH_NUMBERS:
                month, day = MONTH_NUMBERS[args[1].lower()], int(args[0])
            else:
                raise ValueError('Use a month name, such as !history December 8.')
        else:
            raise ValueError('Use !history, !history MM-DD, or !history Month Day.')
        try:
            date(2000, month, day)  # leap-day aware validation
        except ValueError:
            raise ValueError('That is not a valid calendar date.')
        return month, day, MONTHS[month - 1], False

    def history(self, irc, msg, args, rest):
        """[MM-DD | Month Day]

        Show two notable historical events from the bundled calendar for today
        or for the requested date. Examples: !history, !history 12-08,
        !history December 8.
        """
        words = rest.split() if rest else []
        try:
            month, day, month_name, is_today = self._date(words)
        except (ValueError, OverflowError) as error:
            irc.reply(str(error))
            return
        key = f'{month:02d}-{day:02d}'
        events = self._load().get(key, [])
        if not events:
            irc.reply(f'HistoryNow | No bundled events are available for {month_name} {day}.')
            return
        pieces = []
        for event in events[:2]:
            text = ' '.join(event['text'].split())
            text = ''.join(ch for ch in text if ch >= ' ' and ch != '\x7f')
            if len(text.encode('utf-8')) > 112:
                text = text.encode('utf-8')[:109].decode('utf-8', 'ignore')
                text = text.rsplit(' ', 1)[0].rstrip(' ,;:') + '…'
            pieces.append(f"{event['year']} — {text}")
        source = f'https://en.wikipedia.org/wiki/{month_name}_{day}#Events'
        irc.reply(f"HistoryNow | {month_name} {day} | " + ' | '.join(pieces)
                  + f' | Wikipedia (CC BY-SA 4.0): {source}', prefixNick=False)

    history = wrap(history, [optional('text')])


Class = HistoryNow
