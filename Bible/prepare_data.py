#!/usr/bin/env python3
"""Expand the included GitHub data archive into the verified offline Bible database."""
from pathlib import Path
import gzip
import hashlib
import os
import sqlite3
import tempfile

EXPECTED_SIZE = 27422720
EXPECTED_SHA256 = "0d465836615d614fc8c113d38bd1546392ebcfb9d2b7a1ef707183a3b2fc25d4"
EXPECTED_COUNTS = {"KJV": 31103, "WEB": 31102, "ASV": 31103}
ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "scripture.sqlite3"
ARCHIVE = ROOT / "scripture.sqlite3.gz"

def verify(path):
    if path.stat().st_size != EXPECTED_SIZE:
        raise ValueError("Unexpected database size.")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != EXPECTED_SHA256:
        raise ValueError("Database checksum mismatch.")
    conn = sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)
    try:
        if conn.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("SQLite integrity check failed.")
        if dict(conn.execute("SELECT version,count(*) FROM verses GROUP BY version")) != EXPECTED_COUNTS:
            raise ValueError("Unexpected scripture record counts.")
    finally:
        conn.close()

def main():
    if TARGET.is_file():
        verify(TARGET)
        print("Bible scripture database is already installed and verified.")
        return
    if TARGET.exists():
        raise ValueError("Database destination is not a regular file.")
    if not ARCHIVE.is_file():
        raise ValueError("Bundled scripture.sqlite3.gz not found; copy the complete Bible folder.")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=ROOT, prefix=".scripture-", delete=False) as dest:
            tmp = Path(dest.name)
            length=0
            with gzip.open(ARCHIVE,"rb") as source:
                while chunk := source.read(1024*1024):
                    length += len(chunk)
                    if length > EXPECTED_SIZE:
                        raise ValueError("Archive expands beyond expected size.")
                    dest.write(chunk)
            dest.flush()
            os.fsync(dest.fileno())
        verify(tmp)
        os.chmod(tmp,0o644)
        # A same-directory hard link installs without overwriting any file that
        # has appeared since the existence check.
        os.link(tmp,TARGET)
        print("Bible database installed: KJV, WEB and ASV; 93,308 records verified.")
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)

if __name__ == "__main__":
    try:
        main()
    except (OSError, EOFError, ValueError, sqlite3.Error) as exc:
        raise SystemExit("Bible data setup stopped: "+str(exc))
