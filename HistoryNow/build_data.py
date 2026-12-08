#!/usr/bin/env python3
"""Download a two-events-per-date Wikipedia snapshot into events.json."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from html import unescape
import json
import re
import time
import urllib.error
import urllib.request
import urllib.parse

BASE = 'https://en.wikipedia.org/api/rest_v1/feed/onthisday/events/{month:02d}/{day:02d}'
UA = 'HistoryNow-Limnoria/1.0 (https://github.com/PickleRick83/limnoria-plugins; dataset maintainer contact via GitHub)'


def request_day(day):
    url = BASE.format(month=day.month, day=day.day)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                payload = json.load(response)
            entries = []
            seen = set()
            for event in payload.get('events', []):
                text = re.sub(r'\\s+', ' ', unescape(event.get('text', ''))).strip()
                if not text or event.get('year') is None:
                    continue
                pages = event.get('pages') or []
                page = next((p for p in pages if p.get('type') == 'standard'), pages[0] if pages else {})
                title = page.get('title') or page.get('titles', {}).get('canonical')
                if not title:
                    continue
                title = title.strip()
                if (text, title) in seen:
                    continue
                seen.add((text, title))
                entries.append({'year': int(event['year']), 'text': text,
                                'title': title,
                                'url': 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(title.replace(' ', '_'))})
                if len(entries) == 2:
                    break
            return f'{day.month:02d}-{day.day:02d}', entries
        except (OSError, ValueError, urllib.error.URLError) as error:
            if attempt == 3:
                raise RuntimeError(f'Could not fetch {day:%m-%d}: {error}') from error
            time.sleep(1.5 * (attempt + 1))


def main():
    import urllib.parse
    # Build against leap year 2000, so February 29 is included exactly once.
    days = []
    current = date(2000, 1, 1)
    while current.year == 2000:
        days.append(current)
        current += timedelta(days=1)
    result = {}
    # Be a polite API client: limit concurrency and pace requests.
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(request_day, day): day for day in days}
        for future in as_completed(futures):
            key, entries = future.result()
            result[key] = entries
            print(f'{key}: {len(entries)} events')
            time.sleep(.12)
    result = dict(sorted(result.items()))
    path = __import__('pathlib').Path(__file__).with_name('events.json')
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {len(result)} dates / {sum(map(len, result.values()))} events to {path}')


if __name__ == '__main__':
    main()
