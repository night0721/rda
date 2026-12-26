import os
import subprocess
import time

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
