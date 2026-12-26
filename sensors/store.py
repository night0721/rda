"""storage/rda.db: machine samples, and events their own source forgets.

Neovim only keeps the last save of a file, reflogs expire and core dump records
are rotated, so they are copied here. Shell and Firefox history are not: they
keep themselves, and clearing them should really clear them.
"""
import pathlib
import sqlite3
from contextlib import closing

DB = pathlib.Path(__file__).resolve().parent.parent / "storage" / "rda.db"

FIELDS = ("cpu", "mem", "temp", "gpu", "battery", "disk", "cpu_top",
          "cpu_top_share", "mem_top")

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    at INTEGER PRIMARY KEY,     -- start of the minute
    cpu REAL, mem REAL,         -- percent, cpu is the average of the minute
    temp REAL, gpu REAL,        -- degrees C, percent
    battery REAL, disk REAL,    -- percent, disk is the one holding home
    cpu_top TEXT,               -- program that used the most CPU
    cpu_top_share REAL,         -- and how much of the machine it used, percent
    mem_top TEXT
);
CREATE TABLE IF NOT EXISTS events (
    kind TEXT, at REAL, place TEXT,
    PRIMARY KEY (kind, at, place)
) WITHOUT ROWID;
"""


def _open():
    DB.parent.mkdir(exist_ok=True)
    if not DB.exists():
        DB.touch(mode=0o600)
    con = sqlite3.connect(DB, timeout=10)
    con.executescript(SCHEMA)
    return closing(con)


def add_sample(at, sample):
    """One row a minute, whoever records it first."""
    with _open() as con, con:
        con.execute(
            f"INSERT OR IGNORE INTO samples (at, {', '.join(FIELDS)}) "
            f"VALUES (?{', ?' * len(FIELDS)})",
            (int(at) // 60 * 60, *(sample.get(f) for f in FIELDS)))


def samples(since):
    with _open() as con:
        con.row_factory = sqlite3.Row
        return con.execute("SELECT * FROM samples WHERE at >= ? ORDER BY at",
                           (since,)).fetchall()


def remember(kind, events):
    """Keep (time, place) events and return every one known of that kind."""
    with _open() as con:
        with con:
            con.executemany("INSERT OR IGNORE INTO events VALUES (?, ?, ?)",
                            [(kind, at, place) for at, place in events])
        return con.execute("SELECT at, place FROM events WHERE kind = ? "
                           "ORDER BY at", (kind,)).fetchall()
