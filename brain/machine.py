"""CPU, memory and temperature over time, and what was behind them."""
from collections import Counter

from sensors import store, system

SERIES = ("cpu", "mem", "temp", "gpu")
STEPS = (60, 300, 900, 3600, 7200, 21600, 86400, 604800)
BUSY = 60                # percent CPU over a whole minute


def series(rows, now, points=300):
    """Average and peak per step, with None where nothing was recorded."""
    if not rows:
        return {"step": 60, "from": now, "values": {}}
    start = rows[0]["at"]
    step = next((s for s in STEPS if (now - start) / s <= points), STEPS[-1])
    start -= start % step
    size = int((now - start) // step) + 1
    values = {}
    for field in SERIES:
        slots = [[] for _ in range(size)]
        for r in rows:
            if r[field] is not None and r["at"] <= now:
                slots[(r["at"] - start) // step].append(r[field])
        if any(slots):
            values[field] = {
                "avg": [round(sum(s) / len(s), 1) if s else None for s in slots],
                "max": [max(s) if s else None for s in slots]}
    return {"step": step, "from": start, "values": values}


def insights(rows):
    out = []
    health = system.battery_health()
    if health and health[0] < 75:
        out.append({
            "weight": 55,
            "title": f"Your battery holds {health[0]:.0f}% of what it did new",
            "detail": (f"After {health[1]:,} charge cycles. " if health[1]
                       else "") + "Stopping the charge at 80% slows the wear, "
                      "if your laptop supports it.",
        })
    disk = system.disk_used()
    if disk >= 90:
        out.append({
            "weight": 88,
            "title": f"The disk with your home directory is {disk:.0f}% full",
            "detail": "Builds and package upgrades fail in odd ways when it "
                      "runs out.",
            "command": "ncdu ~",
        })
    busy = [r for r in rows if r["cpu"] is not None and r["cpu"] >= BUSY]
    if len(busy) >= 10:
        name, n = Counter(r["cpu_top"] for r in busy).most_common(1)[0]
        out.append({
            "weight": 58,
            "title": f"{name} is behind most of your CPU load"
                     if n * 2 > len(busy) else
                     f"The CPU was busy for {len(busy)} minutes",
            "detail": f"It used the most CPU in {n} of the {len(busy)} minutes "
                      f"above {BUSY}%." if n * 2 > len(busy) else
                      f"No single program is to blame. {name} led with {n}.",
        })
    full = [r for r in rows if r["mem"] is not None and r["mem"] >= 85]
    if len(full) >= 10:
        name, _ = Counter(r["mem_top"] for r in full).most_common(1)[0]
        out.append({
            "weight": 57,
            "title": f"Memory was over 85% full for {len(full)} minutes",
            "detail": f"{name} was usually the largest program at the time.",
        })
    return out


def report(since, now):
    rows = store.samples(since)
    return {**series(rows, now), "minutes": len(rows),
            "insights": insights(rows)}
