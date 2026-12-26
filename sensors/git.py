import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from sensors.runlog import current_repo


def _git(path, *args):
    # Read only: never take the index lock or start a repo's fsmonitor hook
    return subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", "-C", path, *args],
        stderr=subprocess.DEVNULL, timeout=10,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
    ).decode(errors="replace").strip()


def get_git_stats(path=None):
    """Stats for path, or for the repo you last ran a command in."""
    try:
        path = path or current_repo() or "."
        last_commit_time = int(_git(path, "log", "-1", "--format=%ct"))
        # TODO: Should detect if there is a commit
        mins_since_commit = (time.time() - last_commit_time) / 60
        diff = _git(path, "diff", "--shortstat")
        return {
            "repo": os.path.basename(_git(path, "rev-parse", "--show-toplevel")),
            "branch": _git(path, "rev-parse", "--abbrev-ref", "HEAD"),
            "minutes_since_commit": round(mins_since_commit, 2),
            "has_unstaged_changes": bool(diff),
            "diff_summary": diff,
        }
    except Exception:
        return {"repo": None, "branch": None, "minutes_since_commit": None,
                "has_unstaged_changes": False, "diff_summary": ""}


def repo_status(path):
    """Uncommitted files, unpushed commits and when you committed here.

    The reflog is used for commits as it only has what was done on this
    machine, whichever author email the repo was using.
    """
    info = {"dirty": 0, "unpushed": 0, "commits": [], "mine": False}
    try:
        for line in _git(path, "status", "--porcelain=v2",
                         "--branch").splitlines():
            if line.startswith("# branch.ab"):
                info["unpushed"] = int(line.split()[2])
            elif not line.startswith("#"):
                info["dirty"] += 1
        for line in _git(path, "log", "-g", "--format=%ct %gs").splitlines():
            when, _, action = line.partition(" ")
            if action.startswith("commit") and "(amend)" not in action:
                info["commits"].append(int(when))
        # Reflogs expire, so an old project may only be known by its author
        info["mine"] = bool(info["commits"] or _git(
            path, "log", "-1", "--fixed-strings", "--author",
            f"<{_git(path, 'config', 'user.email')}>", "--format=%h"))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return info


def repos_status(paths):
    paths = list(paths)
    with ThreadPoolExecutor(max_workers=6) as pool:
        return dict(zip(paths, pool.map(repo_status, paths)))
