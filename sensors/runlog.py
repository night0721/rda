"""Read what the 90s shell (https://github.com/night0721/90s) records.

$XDG_STATE_HOME/90s_runlog   finished_at \t duration_ms \t exit_code \t cwd \t command
$XDG_STATE_HOME/90s_cdhist   visited_at \t directory
~/.rc                        aliases, one name=value per line
"""
import os
import pathlib
from collections import namedtuple

HOME = pathlib.Path.home()
STATE = pathlib.Path(os.getenv("XDG_STATE_HOME") or HOME / ".local/state")
RUNLOG = STATE / "90s_runlog"
CDHIST = STATE / "90s_cdhist"
ALIASES = HOME / ".rc"

# end is when the command finished, start is derived from its duration
Run = namedtuple("Run", "start end code cwd cmd")

_cache = {}


def _cached(path, parse):
    """Parse a file again only when it has changed."""
    try:
        st = os.stat(path)
    except OSError:
        return []
    stamp = (st.st_mtime_ns, st.st_size)
    hit = _cache.get(path)
    if not hit or hit[0] != stamp:
        with open(path, errors="replace") as f:
            hit = _cache[path] = (stamp, parse(f))
    return hit[1]


def _parse_runs(lines):
    runs = []
    for line in lines:
        parts = line.rstrip("\n").split("\t", 4)
        try:
            end, dur, code = (int(x) for x in parts[:3])
            cwd, cmd = parts[3:]
        except ValueError:
            continue
        if cmd.strip():
            runs.append(Run(end - dur / 1000, end, code, cwd, cmd.strip()))
    return runs


def _parse_visits(lines):
    visits = []
    for line in lines:
        ts, _, path = line.rstrip("\n").partition("\t")
        if ts.isdigit() and path:
            visits.append((int(ts), path))
    return visits


def _parse_aliases(lines):
    aliases = []
    for line in lines:
        line = line.strip()
        if line.startswith("#"):
            continue
        name, eq, value = line.removeprefix("alias ").partition("=")
        if eq and name.strip():
            aliases.append((name.strip(), value.strip().strip("\"'")))
    return aliases


def load_runs():
    return _cached(RUNLOG, _parse_runs)


def load_visits():
    return _cached(CDHIST, _parse_visits)


def load_aliases():
    return dict(_cached(ALIASES, _parse_aliases))


def repo_root(cwd):
    """Nearest parent with a .git, stopping at home like 90s does."""
    path = pathlib.Path(cwd)
    for d in (path, *path.parents):
        if d == HOME or d == d.parent:
            return None
        if (d / ".git").exists():
            return str(d)
    return None


def current_repo():
    """The repository a command was most recently run in."""
    for run in reversed(load_runs()):
        root = repo_root(run.cwd)
        if root:
            return root
    return None
