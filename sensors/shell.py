import time
import pathlib

ACTIVITY_LOG = pathlib.Path.home() / ".devpet_activity"


def record_command_exec():
    ACTIVITY_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(ACTIVITY_LOG, "a") as f:
        f.write(f"{int(time.time())}\n")


def get_shell_activity(minutes=10):
    if not ACTIVITY_LOG.exists():
        return {"commands_last_min": 0, "recent_activity": False}
    now = time.time()
    with open(ACTIVITY_LOG) as f:
        times = [int(x) for x in f.read().split() if x.isdigit()]
    recent = [t for t in times if now - t < minutes * 60]
    return {
        "commands_last_min": len([t for t in times if now - t < 60]),
        "recent_activity": len(recent) > 0,
        "commands_last_10min": len(recent)
    }
