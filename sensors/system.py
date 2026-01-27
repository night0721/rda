import os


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
