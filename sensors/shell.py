import time
import pathlib

from sensors.runlog import load_runs

ACTIVITY_LOG = pathlib.Path.home() / ".devpet_activity"


def record_command_exec():
    ACTIVITY_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(ACTIVITY_LOG, "a") as f:
        f.write(f"{int(time.time())}\n")


def get_command_times():
    """When commands finished, from 90s and from the PROMPT_COMMAND hook."""
    times = [run.end for run in load_runs()]
    if ACTIVITY_LOG.exists():
        with open(ACTIVITY_LOG) as f:
            times += [int(x) for x in f.read().split() if x.isdigit()]
    return times


def get_shell_activity(minutes=10):
    now = time.time()
    times = get_command_times()
    recent = [t for t in times if now - t < minutes * 60]
    return {
        "commands_last_min": len([t for t in times if now - t < 60]),
        "recent_activity": len(recent) > 0,
        "commands_last_10min": len(recent),
        "last_command": max(times, default=0),
    }
