"""XP for what you really did, worked out from the same history as the insights.

Nothing is counted up while rda runs, so work done without it counts too.
"""
import datetime as dt
import time

from brain import insights, machine
from sensors import store

BREAK = 30 * 60          # the duck is asleep by then
COMMIT, COMMANDS, MINUTE, RETURN, SPIKE = 5, 2, 1, 1, 3


def score(past, samples, until):
    """XP per kind of work up to a moment."""
    runs = [r for r in past.runs if r.end <= until]
    commits = [(t, root) for root, times in past.commits.items()
               for t in times if t <= until]
    life = commits + [e for e in past.prompts + past.saves if e[0] <= until]
    seconds = sum(secs for _, secs, _ in insights.hands_on(runs, life))
    signs = sorted([r.start for r in runs] + [r.end for r in runs]
                   + [t for t, _ in life])
    returns = sum(b - a > BREAK for a, b in zip(signs, signs[1:]))
    # A spike is dealt with once a calm minute follows a busy one
    cpu = [(s["at"], s["cpu"]) for s in samples
           if s["cpu"] is not None and s["at"] + 60 <= until]
    spikes = sum(a >= machine.BUSY > b and then - at <= 120
                 for (at, a), (then, b) in zip(cpu, cpu[1:]))
    return {
        "commits": len(commits) * COMMIT,
        "commands": len(runs) // 10 * COMMANDS,
        "hands-on time": int(seconds // 60) * MINUTE,
        "coming back": returns * RETURN,
        "CPU spikes": spikes * SPIKE,
    }


def earned(now=None):
    """All XP so far, and what today brought in per kind of work."""
    now = now or time.time()
    midnight = dt.datetime.combine(dt.date.fromtimestamp(now), dt.time())
    past, samples = insights.history(now), store.samples(0)
    total = score(past, samples, now)
    before = score(past, samples, midnight.timestamp())
    today = {kind: total[kind] - before[kind] for kind in total}
    return {"total": sum(total.values()), "today": today}
