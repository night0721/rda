"""Signs of life outside the shell: Claude Code, Neovim and crash records.

Only times and places are read, never what you typed or wrote.
"""
import json
import os
import pathlib
import subprocess
import time
from collections import namedtuple

from sensors.runlog import HOME, _cached

CLAUDE = pathlib.Path(os.getenv("CLAUDE_CONFIG_DIR") or HOME / ".claude")
STATE = pathlib.Path(os.getenv("XDG_STATE_HOME") or HOME / ".local/state")
UNDO = STATE / "nvim/undo"

Crash = namedtuple("Crash", "at name signal has_core")

_crashes = {"at": 0, "since": None, "data": []}


def _parse_prompts(lines):
    prompts = []
    for line in lines:
        try:
            row = json.loads(line)
            prompts.append((row["timestamp"] / 1000, row["project"]))
        except (ValueError, KeyError, TypeError):
            continue
    return prompts


def claude_prompts():
    """(time, directory) of every prompt typed into Claude Code."""
    return _cached(CLAUDE / "history.jsonl", _parse_prompts)


def nvim_saves():
    """(time, directory) of the last save of each file, from undo files.

    Neovim writes one when 'undofile' is set, named after the file's path with
    % for /.
    """
    try:
        with os.scandir(UNDO) as files:
            return [(f.stat().st_mtime,
                     os.path.dirname(f.name.replace("%", "/"))) for f in files]
    except OSError:
        return []


def crashes(since):
    """What systemd-coredump recorded, asked at most once a minute."""
    if _crashes["since"] == since and time.time() - _crashes["at"] < 60:
        return _crashes["data"]
    try:
        out = subprocess.run(
            ["coredumpctl", "list", "--no-pager", "--json=short",
             "--since", f"@{int(since)}"],
            capture_output=True, timeout=10).stdout
        found = [Crash(r["time"] / 1e6, os.path.basename(r["exe"] or "?"),
                       r["sig"], r["corefile"] == "present")
                 for r in json.loads(out or b"[]")]
    except (OSError, ValueError, KeyError, TypeError,
            subprocess.SubprocessError):
        found = []
    _crashes.update(at=time.time(), since=since, data=found)
    return found
