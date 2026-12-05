# CyberWatch 1.0.1

Live defensive vulnerability intelligence for Limnoria. One trigger: `!cyber`.
Python 3.10+; standard library only; no AI or OSV calls. Automatic
announcements are **disabled by default**.

## Install

Extract the ZIP from the bot's working directory; it contains
`plugins/CyberWatch`. As the bot owner, `!load CyberWatch` and try `!cyber help`.
No API key required for basic usage. Optional free NVD API key:
https://nvd.nist.gov/developers/request-an-api-key

Save an NVD key in a mode-600 file inside the bot data directory.
Configure its filename (not the key itself):
```irc
!config supybot.plugins.CyberWatch.nvdKeyFile nvd-api.key
```
A blank setting uses the public NVD interface. The key is sent only in the
NVD HTTPS API request header; no secrets are shown in IRC.

## Commands

| Command | Meaning |
|---|---|
| `!cyber` / `!cyber summary` | Two latest CISA KEV entries and two Debian security advisories |
| `!cyber cve CVE-2021-44228` | CVE detail, severity, dates, known-exploitation and EPSS context; CVE Program fallback |
| `!cyber search nginx [page]` | NVD keyword matches published in previous 14 days |
| `!cyber latest [page]` | NVD CVEs published in previous 24 hours |
| `!cyber critical [page]` | Critical CVSS v3/v4 CVEs published in previous 7 days |
| `!cyber references CVE-2021-44228` | Official CVE record and tagged advisory/patch references |
| `!cyber kev [page]` | CISA Known Exploited Vulnerabilities, newest additions first |
| `!cyber kev cisco [page]` | Filter KEV by vendor, product or title |
| `!cyber kev CVE-2021-44228` | Catalog status, dates, known ransomware use and required action |
| `!cyber epss CVE-2021-44228` | FIRST EPSS probability and percentile |
| `!cyber history CVE-2021-44228 [page]` | Available EPSS daily history (roughly 30 days) |
| `!cyber debian [page]` | Latest Debian security advisories (DSA) |
| `!cyber debian trixie [page]` | DSA affecting the selected release |
| `!cyber debian nginx [page]` | Debian source package CVEs in trixie, unresolved first |
| `!cyber debian bookworm openssl [page]` | Specific release/package archive status |
| `!cyber debian CVE-2021-44228 [page]` | CVE status across supported tracked releases |
| `!cyber debian trixie CVE-2021-44228` | CVE in a specific release |
| `!cyber status` | Last provider fetch/response status, not an active probe |
| `!cyber help` | Command list |

Use `--notice` for a private IRC NOTICE reply; the original channel
command remains public. Five items per page, with additional headings.
Enter actual source package names and release codenames (trixie,
bookworm, bullseye, forky, sid). Search results may change as source
snapshots refresh.

## Opt-in scheduled alerts

The following commands can be sent by a recognized bot owner in the
destination channel or privately to the bot with the destination channel
appended as the final argument. Private commands target the current IRC
network; the bot must be connected and joined to enable alerts. Management
responses always go privately by NOTICE.

```irc
!cyber watch add nginx
!cyber watch add openssl
!cyber watch add openssh
!cyber watch add linux kernel
!cyber watch list
!cyber interval 30
!cyber alerts status
!cyber alerts on
```

For example, to manage alerts privately, use:

```irc
/msg YourBot cyber alerts on #example
/msg YourBot cyber alerts status #example
/msg YourBot cyber watch add nginx #example
/msg YourBot cyber watch list #example
/msg YourBot cyber interval 30 #example
/msg YourBot cyber alerts off #example
```

- `!cyber alerts off` disables the channel's announcements.
- `!cyber watch remove openssl` removes an exact watch term.
- Poll interval: 15–1440 minutes, default 30.
- New CISA KEV entries and DSA advisories are announced when enabled.
  Critical CVE alerts only match configured watch terms against recent
  NVD descriptions (48-hour last-modified window; CVSS v3/v4).
  Keyword-based matches can miss or overmatch affected products.
- The first successful poll for each source establishes a baseline,
  so historical results are not announced. Watchlist changes reset
  the critical-feed baseline. Disable/re-enable establishes new baselines.
- Up to three individual alert messages per destination per poll;
  additional unseen records remain eligible on a future poll while
  in the provider's snapshot. Short outages can delay or miss records.
- Only one announcing network per case-insensitive channel name.
  Enable on the desired origin network; to move it, turn alerts off
  then on from the other network. PyLink relays the single message.
  The same named channel on unrelated networks cannot hold separate
  alert destinations in this release.
- RelayGuard handles incoming mirrored queries normally; CyberWatch
  separately chooses one outgoing alert origin. It confirms the bot
  is connected and joined before queuing an announcement.
- Alert state is persisted atomically in the bot data directory as
  `CyberWatch-alerts.json` (mode 600). IDs are recorded before queuing
  to prioritize avoiding duplicates across restarts; if the connection
  fails immediately afterward, an announcement can be lost. This is
  not guaranteed-delivery incident monitoring. Corrupt state fails
  closed; no automatic alerts until the owner investigates.
- No provider polling starts while all destinations are disabled.
  The worker stops on plugin unload. Settings and recent seen IDs survive
  reloads. No system services, package changes or host scans are performed.

## Data and limitations

- NVD CVE API 2.0: https://nvd.nist.gov/developers/vulnerabilities.
  Bounded recent windows, up to 2,000 results per CVSS filter/query;
  overly broad queries return an error. Snapshots are aligned to 15-minute
  UTC boundaries. Fresh NVD requests are paced at least 6.1 seconds
  apart, with 10-minute compact record caching and HTTP 429 backoff.
  This product uses the NVD API but is not endorsed or certified by NVD.
- CVE Program: https://cveawg.mitre.org/api-docs/ — official record fallback
  for exact CVE lookups only, including CNA-provided metrics when present.
  Metrics may be missing; labels display selected CVSS version and assessor.
  No attempt is made to infer missing scores.
- CISA KEV: https://www.cisa.gov/known-exploited-vulnerabilities-catalog —
  official JSON mirror at https://github.com/cisagov/kev-data, cached 15 min.
  Non-membership is not evidence that a CVE is unexploited; due dates are
  CISA remediation deadlines, not universal deadlines.
- FIRST EPSS: https://api.first.org/epss/ — one CVE per lookup, cached
  one hour; probability of exploitation in the wild in the next 30 days,
  not the probability of compromise of a particular server. Scores may be absent.
- Debian security advisory list from the official Security Tracker project:
  https://salsa.debian.org/security-tracker-team/security-tracker/-/raw/master/data/DSA/list
  (verified format; cached 15 minutes). DSA list is not the separate LTS DLA feed.
- Debian tracker JSON: https://security-tracker.debian.org/tracker/data/json
  fetched only when requesting a package/CVE archive lookup, bounded to
  128 MiB decoded data, compact release index cached one hour. This first
  lookup can take longer and temporarily consume additional RAM.
  Tracker results are **archive status**, not an audit of the bot host or
  the requesting user's system. Fixed versions may be distribution backports.
  Unknown/undetermined entries remain unknown; do not treat absence as safety.
- Provider failure is reported separately from a negative lookup. Other
  commands remain usable. All source URLs are predefined. Responses are
  length-bounded, stripped of untrusted IRC formatting, and no exploit
  code or active vulnerability testing is included.

## Tests

`python3 -m unittest test_cyberwatch -v` in the plugin directory.
32 automated offline tests cover provider formats, fallback, pagination, cache,
CVE validation, package status, permission gating, NOTICE and persistent
alert rules. Also checked actual Limnoria plugin registration, colors, and
single-origin scheduled message creation using sample data.
NVD, CVE Program, CISA mirror, FIRST EPSS and Debian DSA endpoints were
checked against public response data; confirm all live access from the bot,
especially the Debian tracker JSON and NVD list/search queries.
