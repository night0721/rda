"""Pages you opened in Firefox. Nothing read here is stored or sent anywhere."""
import os
import re
import shutil
import sqlite3
import tempfile
import time
from collections import namedtuple
from contextlib import closing
from functools import lru_cache

from sensors.runlog import HOME

ROOTS = (HOME / ".mozilla/firefox", HOME / ".config/mozilla/firefox")
REUSE = 10 * 60          # seconds to keep a copy, as history changes all the time

Visit = namedtuple("Visit", "at host url title")

DOCS = re.compile(
    r"(^|\.)(stackoverflow\.com|stackexchange\.com|superuser\.com"
    r"|askubuntu\.com|serverfault\.com|(wiki|man|bbs)\.archlinux\.org"
    r"|cppreference\.com|man7\.org|readthedocs\.io|npmjs\.com|crates\.io"
    r"|pkg\.go\.dev|developer\.\S+|docs?\.(?!google\.)\S+)$")
ASK_AI = re.compile(
    r"(^|\.)(chatgpt\.com|claude\.ai|gemini\.google\.com|perplexity\.ai"
    r"|chat\.deepseek\.com|grok\.com|aistudio\.google\.com)$")
FORUMS = re.compile(r"(^|\.)(stackoverflow|stackexchange|superuser|askubuntu"
                    r"|serverfault)\.com$")

@lru_cache(maxsize=None)
def kind(host):
    """docs, ai, forum (also docs) or None."""
    if ASK_AI.search(host):
        return "ai"
    if FORUMS.search(host):
        return "forum"
    return "docs" if DOCS.search(host) else None


_cache = {"at": 0, "visits": []}


def _profile():
    """The history file in use, when there are several profiles."""
    found = [p for root in ROOTS for p in root.glob("*/places.sqlite")]
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def _load(path):
    # Firefox keeps its database locked while it runs, so read a private copy
    with tempfile.TemporaryDirectory(prefix="rda-") as tmp:
        copy = os.path.join(tmp, "places.sqlite")
        shutil.copyfile(path, copy)
        if os.path.exists(f"{path}-wal"):
            shutil.copyfile(f"{path}-wal", copy + "-wal")
        with closing(sqlite3.connect(copy)) as con:
            # Links, typed addresses and bookmarks: not redirects or reloads
            rows = con.execute(
                "SELECT v.visit_date / 1e6, p.rev_host, p.url, p.title "
                "FROM moz_historyvisits v JOIN moz_places p "
                "ON p.id = v.place_id WHERE v.visit_type IN (1, 2, 3) "
                "ORDER BY v.visit_date").fetchall()
    return [Visit(at, host[::-1].strip(".").removeprefix("www."), url, title)
            for at, host, url, title in rows if host and host != "."]


def visits():
    if time.time() - _cache["at"] > REUSE:
        try:
            path = _profile()
            _cache["visits"] = _load(path) if path else []
        except (OSError, sqlite3.Error) as e:
            print(f"Could not read Firefox history: {e}")
        _cache["at"] = time.time()
    return _cache["visits"]
