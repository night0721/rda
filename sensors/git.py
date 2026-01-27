import subprocess
import time
import os

def get_git_stats(path="/home/night/.nky/git/night0721.xyz"):
    try:
        pwd = os.getcwd()
        os.chdir(path)
        last_commit_time = int(subprocess.check_output(["git", "log",
                                                        "-1", "--format=%ct"]).strip())
        # TODO: Should detect if there is a commit
        mins_since_commit = (time.time() - last_commit_time) / 60
        diff = subprocess.check_output(["git", "diff",
                                        "--shortstat"]).decode() .strip()
        branch = subprocess.check_output(["git", "rev-parse", "--abbrev-ref",
                                          "HEAD"]).decode().strip()
        repo = os.path.basename(subprocess.check_output(["git", "rev-parse",
                                                         "--show-toplevel"]).decode().strip())
        os.chdir(pwd)

        return {
            "repo": repo,
            "branch": branch,
            "minutes_since_commit": round(mins_since_commit, 2),
            "has_unstaged_changes": bool(diff),
            "diff_summary": diff,
        }
    except Exception:
        return {"repo": None, "branch": None, "minutes_since_commit": None,
                "has_unstaged_changes": False, "diff_summary": ""}
