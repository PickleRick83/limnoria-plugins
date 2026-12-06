# Data provenance and reference notes

The included read-only SQLite database was constructed from the public-domain
Bible text data in Scrollmapper's 2024 branch. Scripture is not AI-generated.

Upstream repository: https://github.com/scrollmapper/bible_databases/tree/2024

| Edition | Upstream source | Git blob SHA-1 | Numbered records |
|---|---|---|---:|
| KJV (1769 textual tradition) | https://github.com/scrollmapper/bible_databases/blob/2024/json/t_kjv.json | 00a174447480de80d262ffce6df53094c6cea090 | 31,103 |
| World English Bible (archived edition) | https://github.com/scrollmapper/bible_databases/blob/2024/json/t_web.json | 515cf26617bfd6a3da7288a5a6188e5b38391286 | 31,102 |
| ASV (1901) | https://github.com/scrollmapper/bible_databases/blob/2024/json/t_asv.json | 8e2ef523e45c8bfbbc2fb068990a4fe6df3aa718 | 31,103 |

The source data is archived and may differ from current publisher revisions.
Verse numbering differs by edition; the database preserves source book,
chapter and verse numbers. In WEB, curly-braced editorial/translation
annotations were excluded from main verse text; JSON-source escaped
quotation marks were decoded for display. Whitespace was normalized. Seven
WEB numbered records contain only annotations and are explicitly shown as
having no main verse text. They are excluded from random verse selection.
No verse content is invented for missing numbers. KJV and ASV source wording
is preserved other than whitespace normalization. The bundled corpus is the
66-book Protestant collection and does not include the Apocrypha or other
canons.

KJV: public domain in the United States and many other jurisdictions; UK
Crown rights may apply. ASV: 1901 edition public domain in the United States.
WEB: dedicated to the public domain; World English Bible is a trademark of
eBible.org. Use the name only for the unchanged scripture text. The archived
edition is identified explicitly; the removal of source annotations is not a
new translation. See the publisher for current official texts:

- https://ebible.org/details.php?id=engwebp
- https://ebible.org/details.php?id=eng-asv
- https://ebible.org/details.php?id=eng-kjv

Scrollmapper's repository code is under the MIT license; this package uses
its public-domain scripture data rather than incorporating project code.
See the upstream repository for its attribution and distribution terms.
No copyrighted modern translations, commentary or lyrics are included.

## Historical and literary notes

The reference module consists of original concise summaries of the biblical
texts, with explicit scripture reading references. It separates narrative
accounts and Christian beliefs from independently attested historical context.
Additional dated historical context is based on:

- Metropolitan Museum of Art, *The Eastern Mediterranean and Syria, 1000 B.C.–1 A.D.*:
  https://www.metmuseum.org/toah/ht/04/wae
- Metropolitan Museum of Art, *Phoenicia and the Bible*:
  https://www.metmuseum.org/exhibitions/listings/2014/assyria-to-iberia/blog/posts/phoenicia-and-the-bible
- Metropolitan Museum of Art, *The Cyrus Cylinder and Ancient Persia*:
  https://www.metmuseum.org/exhibitions/listings/2013/cyrus-cylinder

Book summaries, topical references, dictionary definitions and literary notes
are original reference material, not quotations from commercial commentaries.

## Database

The bundled database schema uses `verses(version, book, chapter, verse, text,
folded)` with a composite primary key, and a `sources` table. The text is
read-only at runtime. SQLite integrity check returned OK. Source record counts
and all 66 books were validated for each edition; the daily reading references
were checked in all three versions.

SHA-256 of the bundled SQLite database:
`0d465836615d614fc8c113d38bd1546392ebcfb9d2b7a1ef707183a3b2fc25d4`

The repository stores the database as `scripture.sqlite3.gz`; use the bundled
`prepare_data.py` to expand and verify it before loading the plugin.
SHA-256 of the compressed archive:
`55f881e9fa259161f4784c17680e18fceaf15677d7cd2a72aa4a155ca7de2472`
