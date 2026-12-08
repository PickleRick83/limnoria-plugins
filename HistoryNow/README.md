# HistoryNow

A Limnoria plugin that posts two notable historical events for today's date or a date the user chooses. Events are bundled, so commands work without an API key or live network request.

## Commands

- `!history` — today's events.
- `!history 12-08` — events for a numeric month and day.
- `!history December 8` — events for a named month and day.

The command sends one concise IRC reply with up to two events, their years, a linked calendar-date source, and license attribution. It shows one event if the bundled source has only one usable event for a date.

## Install

Copy the `HistoryNow` directory into a configured Limnoria plugin directory and load it as the bot owner:

```text
!load HistoryNow
```

No extra Python packages or API keys are needed.

## Data and attribution

`events.json` contains selected English Wikipedia “On this day” event summaries. The summaries are provided under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Each bundled item stores its article title, linked article URL, year and excerpt, for individual attribution; the live reply links the calendar-date page. Dataset-level attribution: **Wikipedia contributors**, “On this day” events, English Wikipedia, retrieved 2026-12-08. Individual articles are linked per event. The dataset is a snapshot and may become stale; update it by rerunning `build_data.py`.

Wikimedia API documentation: [On this day feed](https://www.mediawiki.org/wiki/Wikifeeds/en) (experimental endpoint). This independent plugin is not affiliated with or endorsed by the Wikimedia Foundation.

## Refresh the bundled dataset

From the repository root, run:

```bash
python3 HistoryNow/build_data.py
```

The builder fetches each month/day once, selects the first two usable event records, and writes the source article links into `events.json`. Review generated changes before publishing a refreshed snapshot.

## License

Plugin code: MIT. Bundled Wikipedia-derived event summaries: CC BY-SA 4.0. See `LICENSE` and `DATA-LICENSE.md`.
