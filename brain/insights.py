"""Turn the 90s shell log and git state into things worth acting on."""
import datetime as dt
import difflib
import os
import re
import time
from collections import Counter, defaultdict, namedtuple

from brain import machine
from sensors import firefox, git, runlog, signs, store

QUIET = 15 * 60          # stop the clock after this long without a sign of life
STALE = 2 * 86400        # work left alone this long is worth a nudge
# The shell reports these when you close the window, press Ctrl-C or Ctrl-Z
INTERRUPTED = {129, 130, 131, 141, 143, 146, 147, 148}
CRASHES = {132: "illegal instruction", 134: "aborted", 135: "bus error",
           136: "arithmetic error", 139: "segfault"}
SECRET = re.compile(
    r"(?i)(pass(word|wd)?|secret|token|api[-_]?key|authorization|bearer)"
    r"|://[^/\s]+:[^@\s]+@|[A-Za-z0-9_\-+/=]{32,}")

# commits has the times per repository, last when you were in each
History = namedtuple("History", "runs prompts saves commits states last root_of")

_repos = {"at": 0, "key": None, "data": {}}


def short(path):
    home = str(runlog.HOME)
    if path == home or path.startswith(home + "/"):
        return "~" + path[len(home):]
    return path


def program(cmd):
    """First word, skipping FOO=bar assignments."""
    words = cmd.split()
    for word in words:
        if not re.match(r"[A-Za-z_]\w*=", word):
            return word
    return words[0].split("=")[0]


def failed(run):
    return run.code != 0 and run.code not in INTERRUPTED


def dropped(run):
    """ssh exits 255 both when it cannot connect and when a session dies."""
    return (run.code == 255 and program(run.cmd) == "ssh"
            and run.end - run.start > 60)


def plural(n, word):
    return f"{n:,} {word}" if n == 1 else f"{n:,} {word}s"


def hours(seconds):
    if seconds < 3600:
        return f"{round(seconds / 60)} min"
    return f"{seconds / 3600:.1f} h"


# ---------------------- Measures ----------------------

def hands_on(runs, life=()):
    """Yield (timestamp, seconds, cwd) of estimated time at the keyboard.

    Adding up durations counts an editor left open overnight, and counts
    parallel shells twice. Instead every start and finish is a sign of life and
    the clock stops QUIET seconds after the last one. Long gaps only earn that
    much when a command had just been started, e.g. opening an editor.

    90s logs the directory a command was typed in, so time after a cd belongs
    to wherever the next command was typed. life has (timestamp, directory) of
    prompts, saves and commits. The time leading up to one was spent there.
    """
    # Many commands are logged as 0 ms, so a start must sort before its finish
    events = sorted([(r.start, 1, r.cwd) for r in runs]
                    + [(r.end, 0, r.cwd) for r in runs]
                    + [(t, 2, cwd) for t, cwd in life],
                    key=lambda e: (e[0], e[1] != 1))
    for (t, kind, cwd), (nxt, next_kind, there) in zip(events, events[1:]):
        gap = nxt - t
        if next_kind == 2 or (next_kind == 1 and kind == 0):
            cwd = there
        if gap <= QUIET:
            yield t, gap, cwd
        elif kind == 1:
            yield t, QUIET, cwd


def repo_state(roots):
    """Git status of each repo, reused for a minute since it is slow."""
    key = frozenset(roots)
    if _repos["key"] != key or time.time() - _repos["at"] > 60:
        _repos.update(at=time.time(), key=key, data=git.repos_status(key))
    return _repos["data"]


def jump_query(target, visits, now):
    """Shortest `j` query that 90s would resolve to target, if there is one."""
    seen = defaultdict(list)
    for ts, path in visits:
        seen[path].append(ts)

    def score(path):
        age = now - max(seen[path])
        factor = (4 if age < 3600 else 2 if age < 86400
                  else .5 if age < 604800 else .25)
        return len(seen[path]) * factor, max(seen[path])

    ranked = sorted((p for p in seen if os.path.isdir(p)), key=score,
                    reverse=True)
    parts = [p for p in target.split("/") if p]
    for words in (parts[-1:], parts[-2:]):
        hit = next((p for p in ranked
                    if all(w.lower() in p.lower() for w in words)), None)
        if hit == target:
            return " ".join(words)
    return None


# ---------------------- Insights ----------------------
# Each returns a list of dicts. weight orders them, most useful first.

def loose_ends(projects, now):
    out = []
    ahead = [p for p in projects if p["unpushed"]]
    if ahead:
        n = sum(p["unpushed"] for p in ahead)
        out.append({
            "weight": 100,
            "title": f"{plural(n, 'commit')} only on this machine",
            "detail": "Not pushed yet: " + ", ".join(
                f"{p['name']} ({p['unpushed']})" for p in ahead) + ".",
            "command": f"git -C {ahead[0]['path']} push",
        })
    stale = [p for p in projects
             if p["dirty"] and p["mine"] and now - p["last"] > STALE]
    if stale:
        stale.sort(key=lambda p: -p["dirty"])
        worst = stale[0]
        days = int((now - worst["last"]) / 86400)
        rest = [f"{p['name']} ({p['dirty']})" for p in stale[1:4]]
        out.append({
            "weight": 90,
            "title": f"{worst['name']} has {plural(worst['dirty'], 'file')} "
                     "with uncommitted changes",
            "detail": f"You last worked there {days} days ago."
                      + (f" Also waiting: {', '.join(rest)}." if rest else ""),
            "command": f"git -C {worst['path']} status",
        })
    return out


def failures(runs):
    by_prog = defaultdict(list)
    for r in runs:
        by_prog[program(r.cmd)].append(r)
    rows = []
    for name, group in by_prog.items():
        bad = [r for r in group if failed(r) and not dropped(r)]
        if not bad:
            continue
        code, n = Counter(r.code for r in bad).most_common(1)[0]
        why = CRASHES.get(code) or {
            126: "not executable", 127: "command not found",
        }.get(code) or ("connection failed" if name == "ssh" and code == 255
                        else f"exit {code}")
        rows.append({"name": name, "runs": len(group), "failed": len(bad),
                     "why": why, "why_count": n, "code": code,
                     "where": short(Counter(
                         r.cwd for r in bad).most_common(1)[0][0])})
    rows.sort(key=lambda r: -r["failed"])
    return rows


def crash_insights(crashes):
    by_name = defaultdict(list)
    for c in crashes:
        # A process and its children can dump together: that is one crash
        if not by_name[c.name] or c.at - by_name[c.name][-1].at > 2:
            by_name[c.name].append(c)
    out = []
    for name, group in by_name.items():
        if len(group) < 3:
            continue
        core = any(c.has_core for c in crashes if c.name == name)
        when = dt.date.fromtimestamp(group[-1].at)
        out.append({
            "weight": 85 + core,  # one you can still open comes first
            "title": f"{name} crashed {len(group)} times",
            "detail": f"Last on {when.day} {when:%B}. "
                      + ("The core dump is still there to open in gdb." if core
                         else "The core dump is gone, but the backtrace was "
                              "kept."),
            "command": f"coredumpctl {'gdb' if core else 'info'} {name}",
        })
    return out


def failure_insights(rows, crashed=()):
    out = []
    for r in rows:
        if r["failed"] < 4 or r["failed"] / r["runs"] < .4:
            continue
        name = r["name"]
        if r["code"] in CRASHES and os.path.basename(name) in crashed:
            continue  # systemd knows more about this one
        if r["code"] in CRASHES:
            out.append({
                "weight": 85,
                "title": f"{name} crashed {r['why_count']} of {r['runs']} runs",
                "detail": f"Mostly a {r['why']}, in {r['where']}. A backtrace "
                          "will beat another run.",
            })
        elif r["code"] == 127:
            out.append({
                "weight": 60,
                "title": f"{name} is not there, and you tried "
                         f"{r['why_count']} times",
                "detail": "The shell could not find it. Install it, fix your "
                          "PATH, or alias it to what you meant.",
            })
        else:
            out.append({
                "weight": 70,
                "title": f"{name} fails more than it should: {r['failed']} of "
                         f"{r['runs']} runs",
                "detail": f"Usual reason: {r['why']} ({r['why_count']} times).",
                "command": f"histgrep -f {name}",
            })
    return out


def dropped_sessions(runs):
    lost = sorted(r.end - r.start for r in runs if dropped(r))
    if len(lost) < 3:
        return []
    return [{
        "weight": 80,
        "title": f"{len(lost)} ssh sessions died on you",
        "detail": f"Half of them within {hours(lost[len(lost) // 2])}. Put "
                  "ServerAliveInterval 30 in ~/.ssh/config, and work inside "
                  "tmux on the server so a drop costs nothing.",
    }]


def navigation(runs, visits, aliases, now):
    def kind(run):
        prog = program(run.cmd)
        prog = program(aliases.get(prog) or prog)
        return prog if prog in ("cd", "ls") else None

    out, moves, listed, hops = [], 0, 0, []
    chain, prev = 0, None
    for r in runs:
        k = kind(r)
        near = prev is not None and r.start - prev.end < 60
        if k == "ls" and near and kind(prev) == "cd":
            listed += 1
        if chain and (not near or k is None):
            # cwd is recorded before a command runs, so this is where it led
            if chain >= 3 and near:
                hops.append(r.cwd)
            chain = 0
        if k == "cd":
            moves += 1
            chain += 1
        prev = r
    if moves >= 20 and listed / moves >= .4:
        out.append({
            "weight": 75,
            "title": f"You list the directory after {listed / moves:.0%} of "
                     "your cd's",
            "detail": f"That is {plural(listed, 'command')} typed by habit. "
                      "90s is your shell: cd could list for you.",
        })
    targets = Counter(hops)
    climbs = targets.pop(str(runlog.HOME), 0)
    if climbs >= 5:
        out.append({
            "weight": 45,
            "title": f"You climbed home one cd at a time, {climbs} times",
            "detail": "cd with nothing after it goes straight to ~.",
        })
    for target, n in targets.most_common(5):
        query = jump_query(target, visits, now)
        if n >= 2 and query:
            out.append({
                "weight": 65,
                "title": f"You walk to {short(target)} one cd at a time",
                "detail": f"{plural(n, 'trip')} there took three or more cd's. "
                          "90s can jump straight to it.",
                "command": f"j {query}",
            })
            break
    return out


def typos(runs):
    pairs = Counter()
    good = Counter(program(r.cmd) for r in runs if r.code == 0)
    for i, r in enumerate(runs):
        wrong = program(r.cmd)
        if r.code != 127 or good[wrong]:
            continue
        for later in runs[i + 1:i + 4]:
            right = program(later.cmd)
            if os.path.basename(wrong) == os.path.basename(right):
                continue  # right name, wrong directory
            if (later.code == 0 and later.end - r.end < 120 and difflib
                    .SequenceMatcher(None, wrong, right).ratio() > .65):
                pairs[wrong, right] += 1
                break
    if sum(pairs.values()) < 3:
        return []
    return [{
        "weight": 30,
        "title": f"{plural(sum(pairs.values()), 'typo')} you fixed right away",
        "detail": ", ".join(f"{a} for {b}" for (a, b), _
                            in pairs.most_common(4)) + ".",
    }]


def alias_ideas(runs, aliases):
    known = set(aliases.values())
    seen = Counter(r.cmd for r in runs if r.code == 0)
    ideas = [(n * len(cmd), n, cmd) for cmd, n in seen.items()
             if n >= 4 and len(cmd) >= 16 and cmd not in known
             and program(cmd) not in ("cd", "j", "export")
             and not SECRET.search(cmd)]
    if not ideas:
        return []
    typed, n, cmd = max(ideas)
    return [{
        "weight": 50,
        "title": f"One command, typed out {n} times",
        "detail": f"“{cmd}” has cost you {typed} keystrokes. Give it a short "
                  "name in ~/.rc.",
    }]


def late_nights(runs):
    night = [r for r in runs if dt.datetime.fromtimestamp(r.end).hour < 5]
    day_count = len(runs) - len(night)
    if len(night) < 40 or not day_count or len(night) / len(runs) < .15:
        return []
    night_rate = sum(map(failed, night)) / len(night)
    day_rate = (sum(map(failed, runs)) - sum(map(failed, night))) / day_count
    if night_rate > day_rate * 1.4:
        verdict = "You make more mistakes then"
    elif day_rate > night_rate * 1.4:
        verdict = "You actually make fewer mistakes then"
    else:
        verdict = "It does not make you sloppier"
    return [{
        "weight": 40,
        "title": f"{len(night) / len(runs):.0%} of your commands run between "
                 "midnight and 5 am",
        "detail": f"{verdict}: {night_rate:.1%} fail at night, {day_rate:.1%} "
                  "in the day.",
    }]


def browsing(visits, since, now):
    out, days, title = [], defaultdict(set), {}
    for v in visits:
        if firefox.kind(v.host) not in ("docs", "forum"):
            continue
        path = re.sub(r"[?#].*", "", v.url)
        if path.split("/", 3)[3:] not in ([], [""]):
            days[path].add(dt.date.fromtimestamp(v.at))
            title[path] = v.title or path
    begin = dt.date.fromtimestamp(since)
    again = [(len(d), path) for path, d in days.items()
             if len(d) >= 4 and max(d) >= begin]
    if again:
        n, path = max(again)
        out.append({
            "weight": 62,
            "title": f"You have looked up the same page on {n} different days",
            "detail": f"“{title[path]}”. Write down the part you need.",
            "link": path,
        })
    recent = Counter(firefox.kind(v.host) for v in visits
                     if since <= v.at <= now)
    ai, forum = recent["ai"], recent["forum"]
    if ai >= 20 and ai > forum * 3:
        out.append({
            "weight": 20,
            "title": f"You opened AI chats {ai:,} times and Stack Overflow "
                     f"{plural(forum, 'time')}",
            "detail": "Pages opened in Firefox, before counting any prompts "
                      "in the terminal.",
        })
    return out


# ---------------------- Report ----------------------

def activity(sources, begin, now):
    """Counts per hour, day or month for each (name, timestamps).

    A slot is None before a source's first record and in the future: that is
    not zero, just unknown.
    """
    today = dt.date.fromtimestamp(now)
    span = (today - begin).days + 1
    if span <= 2:
        unit, form = "hour", "%Y-%m-%dT%H"
        slots = [(dt.datetime.combine(begin, dt.time())
                  + dt.timedelta(hours=h)).strftime(form)
                 for h in range(24 * span)]
    elif span <= 92:
        unit, form = "day", "%Y-%m-%d"
        slots = [(begin + dt.timedelta(days=n)).isoformat()
                 for n in range(span)]
    else:
        unit, form = "month", "%Y-%m"
        first = begin.year * 12 + begin.month - 1
        slots = [f"{m // 12}-{m % 12 + 1:02}" for m in
                 range(first, today.year * 12 + today.month)]
    rows = []
    since = dt.datetime.combine(begin, dt.time()).timestamp()
    current = dt.datetime.fromtimestamp(now).strftime(form)
    for name, times in sources:
        if not times:
            continue
        first = dt.datetime.fromtimestamp(min(times))
        start = first.strftime(form)
        count = Counter(dt.datetime.fromtimestamp(t).strftime(form)
                        for t in times if since <= t <= now)
        rows.append({"name": name, "since": first.date().isoformat(),
                     "counts": [count[s] if start <= s <= current else None
                                for s in slots]})
    return {"unit": unit, "slots": slots, "rows": rows}


def history(now):
    """Everything known about your work, as far back as each source goes."""
    runs = runlog.load_runs()
    start = runs[0].end if runs else 0
    prompts = store.remember("prompt", signs.claude_prompts())
    saves = store.remember("save", signs.nvim_saves())

    # Unfinished work counts however long ago it was, so ask every repo you
    # have been in and not only the ones from this period
    seen = {}
    for t, cwd in [(r.end, r.cwd) for r in runs] + prompts + saves:
        if start <= t <= now:
            seen[cwd] = max(t, seen.get(cwd, 0))
    root_of = {cwd: runlog.repo_root(cwd) for cwd in seen}
    last = {}
    for cwd, t in seen.items():
        if root_of[cwd]:
            last[root_of[cwd]] = max(t, last.get(root_of[cwd], 0))
    states = repo_state(last)
    commits = defaultdict(list)
    for t, root in store.remember("commit", [
            (c, root) for root, state in states.items()
            for c in state["commits"]]):
        commits[root].append(t)
    return History(runs, prompts, saves, commits, states, last, root_of)


def report(days=30, now=None):
    """Everything the dashboard shows. days=0 means the whole log."""
    now = now or time.time()
    every = runlog.load_runs()
    if not every:
        return {"empty": True, "source": short(str(runlog.RUNLOG))}

    today = dt.date.fromtimestamp(now)
    first = dt.date.fromtimestamp(every[0].end)
    begin = first
    if days:
        begin = max(first, today - dt.timedelta(days=days - 1))
    since = dt.datetime.combine(begin, dt.time()).timestamp()
    runs = [r for r in every if since <= r.end <= now]
    aliases = runlog.load_aliases()

    past = history(now)
    commits_by_root, states, root_of = past.commits, past.states, past.root_of
    prompts, saves = ([e for e in events if every[0].end <= e[0] <= now]
                      for events in (past.prompts, past.saves))

    # Time per day and per project
    life = prompts + saves + [(c, root) for root, times
                              in commits_by_root.items() for c in times]
    life = [(t, cwd) for t, cwd in life if since <= t <= now]
    per_day, per_root, total = Counter(), Counter(), 0
    for t, secs, cwd in hands_on(runs, life):
        if t < since:
            continue
        per_day[dt.date.fromtimestamp(t)] += secs
        per_root[root_of.get(cwd) or cwd] += secs
        total += secs

    projects, repos, commit_days = [], [], Counter()
    for root, state in states.items():
        commits = [c for c in commits_by_root[root] if since <= c <= now]
        commit_days.update(dt.date.fromtimestamp(c) for c in commits)
        repos.append({
            "name": os.path.basename(root), "path": short(root),
            "seconds": round(per_root[root]), "last": past.last[root],
            "repo": True, "mine": state["mine"], "commits": len(commits),
            "dirty": state["dirty"], "unpushed": state["unpushed"]})
        if per_root[root] or commits:
            projects.append(repos[-1])
    projects += [{
        "name": short(path), "path": short(path), "repo": False,
        "seconds": round(secs),
    } for path, secs in per_root.items() if path not in states]
    projects.sort(key=lambda p: -p["seconds"])

    cmd_days, grid = Counter(), [[0] * 24 for _ in range(7)]
    fail_days = Counter()
    for r in runs:
        when = dt.datetime.fromtimestamp(r.end)
        cmd_days[when.date()] += 1
        fail_days[when.date()] += failed(r)
        grid[when.weekday()][when.hour] += 1

    prompt_days = Counter(dt.date.fromtimestamp(t) for t, _ in prompts
                          if t >= since)

    fails = failures(runs)
    crashes = signs.crashes(since)
    known = {(c.at, c.name) for c in crashes}
    crashes = sorted(crashes + [
        signs.Crash(at, name, None, False)
        for at, name in store.remember("crash", known)
        if at >= since and (at, name) not in known])
    visits = firefox.visits()
    system = machine.report(since, now)
    crashed = crash_insights(crashes)
    insights = (loose_ends(repos, now) + crashed
                + failure_insights(fails, {c.name for c in crashes})
                + dropped_sessions(runs)
                + navigation(runs, runlog.load_visits(), aliases, now)
                + typos(runs) + alias_ideas(runs, aliases) + late_nights(runs)
                + browsing(visits, since, now) + system.pop("insights"))
    insights.sort(key=lambda i: -i["weight"])

    # Other sources go back further than the shell log
    sources = [("Commands", [r.end for r in every]),
               ("Web pages", [v.at for v in visits]),
               ("Commits", [t for ts in commits_by_root.values() for t in ts]),
               ("Claude prompts", [t for t, _ in past.prompts])]
    oldest = begin
    if days == 0:
        oldest = dt.date.fromtimestamp(
            min(min(times) for _, times in sources if times))
    sites = Counter(v.host for v in visits if since <= v.at <= now)

    span = [begin + dt.timedelta(days=n)
            for n in range((today - begin).days + 1)]
    return {
        "empty": False,
        "from": begin.isoformat(),
        "log_from": first.isoformat(),
        "totals": {"seconds": round(total), "commands": len(runs),
                   "commits": sum(commit_days.values()),
                   "failed": sum(map(failed, runs))},
        "days": [{"date": d.isoformat(), "seconds": round(per_day[d]),
                  "commands": cmd_days[d], "commits": commit_days[d],
                  "failed": fail_days[d], "prompts": prompt_days[d]}
                 for d in span],
        "projects": projects,
        "hours": grid,
        "activity": activity(sources, oldest, now),
        "machine": system,
        "sites": sites.most_common(12),
        "failures": fails[:8],
        "insights": insights,
    }


if __name__ == "__main__":
    # python -m brain.insights: the same insights without the web page
    data = report()
    if data["empty"]:
        print(f"No commands in {data['source']} yet.")
    else:
        t = data["totals"]
        print(f"Since {data['from']}: {hours(t['seconds'])} hands-on, "
              f"{plural(t['commands'], 'command')}, "
              f"{plural(t['commits'], 'commit')}\n")
        for item in data["insights"]:
            print(f"* {item['title']}\n  {item['detail']}")
            if item.get("command"):
                print(f"  $ {item['command']}")
            if item.get("link"):
                print(f"  {item['link']}")
