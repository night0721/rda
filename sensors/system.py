import glob
import os
from collections import Counter


def get_system_metrics():
    """Get system metrics like CPU load, memory usage, and uptime."""
    # CPU load (1, 5, 15min avg)
    load1, load5, load15 = os.getloadavg()

    # Memory
    meminfo = {}
    with open("/proc/meminfo") as f:
        for line in f:
            key, val = line.split(":")
            meminfo[key.strip()] = int(val.strip().split()[0])
    mem_total = meminfo["MemTotal"]
    mem_free = meminfo["MemAvailable"]
    mem_used_percent = round((1 - (mem_free / mem_total)) * 100, 2)

    # Uptime
    with open("/proc/uptime") as f:
        uptime = float(f.read().split()[0])

    return {
        "cpu_load": round(load1, 2),
        "mem_used_percent": mem_used_percent,
        "uptime_minutes": round(uptime / 60, 1)
    }


# ---------------------- Recording ----------------------

def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _number(path, scale=1):
    try:
        return float(_read(path)) / scale
    except (TypeError, ValueError):
        return None


def _cpu_temp():
    for hwmon in glob.glob("/sys/class/hwmon/hwmon*"):
        if _read(f"{hwmon}/name") in ("k10temp", "coretemp", "zenpower",
                                      "cpu_thermal"):
            return _number(f"{hwmon}/temp1_input", 1000)
    return None


def _first(pattern, scale=1):
    values = (_number(p, scale) for p in sorted(glob.glob(pattern)))
    return next((v for v in values if v is not None), None)


# What Firefox calls its processes, cut to 15 characters by the kernel
FIREFOX = {"Isolated Web Co", "Web Content", "WebExtensions", "Privileged Cont",
           "RDD Process", "Socket Process", "Utility Process", "GPU Process",
           "Isolated Servic", "file:// Content", "firefox-bin"}


def _name(comm):
    if comm in FIREFOX:
        return "firefox"
    if comm.startswith("kworker/"):
        return "kworker"
    return comm


def _programs():
    """CPU ticks per process and memory pages per program name."""
    ticks, pages = {}, Counter()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        stat = _read(f"/proc/{pid}/stat")
        if not stat:
            continue
        # The name is in brackets and may itself hold spaces and brackets
        name = _name(stat[stat.index("(") + 1:stat.rindex(")")])
        rest = stat[stat.rindex(")") + 2:].split()
        ticks[pid, rest[19], name] = int(rest[11]) + int(rest[12])
        # Leave shared pages out, or many small processes look huge
        size = (_read(f"/proc/{pid}/statm") or "0 0 0").split()
        pages[name] += int(size[1]) - int(size[2])
    return ticks, pages


class Meter:
    """Readings since the previous read, so short spikes are not missed."""

    def __init__(self):
        self.cpu = self._cpu()
        self.ticks, _ = _programs()

    @staticmethod
    def _cpu():
        # user nice system idle iowait irq softirq steal
        t = [int(x) for x in _read("/proc/stat").split("\n")[0].split()[1:9]]
        return sum(t), t[3] + t[4]

    def read(self):
        total, idle = self._cpu()
        ticks, pages = _programs()
        spent = total - self.cpu[0] or 1
        used = Counter()
        for key, n in ticks.items():
            used[key[2]] += n - self.ticks.get(key, 0)
        top, top_ticks = max(used.items(), key=lambda kv: kv[1])
        sample = {
            "cpu": round(100 * (1 - (idle - self.cpu[1]) / spent), 1),
            "mem": get_system_metrics()["mem_used_percent"],
            "temp": _cpu_temp(),
            "gpu": _first("/sys/class/drm/card*/device/gpu_busy_percent"),
            "battery": _first("/sys/class/power_supply/BAT*/capacity"),
            "disk": disk_used(),
            "cpu_top": top,
            "cpu_top_share": round(100 * top_ticks / spent, 1),
            "mem_top": pages.most_common(1)[0][0],
        }
        self.cpu, self.ticks = (total, idle), ticks
        return sample


def disk_used():
    fs = os.statvfs(os.path.expanduser("~"))
    # Same sum as df: blocks kept for root do not count as yours
    used = fs.f_blocks - fs.f_bfree
    return round(100 * used / (used + fs.f_bavail), 1)


def battery_health():
    """(percent of the original charge it still holds, cycles) or None."""
    for bat in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        for unit in ("charge", "energy"):
            full = _number(f"{bat}/{unit}_full")
            new = _number(f"{bat}/{unit}_full_design")
            if full and new:
                return 100 * full / new, int(_number(f"{bat}/cycle_count") or 0)
    return None
