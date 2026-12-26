"""python -m unittest discover tests"""
import datetime as dt
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from brain import insights, machine, xp  # noqa: E402
from pet import state  # noqa: E402
from sensors import firefox, git, runlog, signs, store  # noqa: E402

NOW = 1_800_000_000


def run(at, cmd, code=0, secs=0, cwd="/x"):
    return runlog.Run(NOW + at - secs, NOW + at, code, cwd, cmd)


def spent(runs):
    return sum(secs for _, secs, _ in insights.hands_on(runs))


class HandsOn(unittest.TestCase):
    def test_editor_left_open_overnight_is_capped(self):
        self.assertEqual(spent([run(36000, "nvim", secs=36000)]),
                         insights.QUIET)

    def test_parallel_shells_are_not_counted_twice(self):
        self.assertEqual(spent([run(600, "make", secs=600),
                                run(600, "make", secs=600)]), 600)

    def test_break_between_commands_does_not_count(self):
        self.assertEqual(spent([run(0, "l"), run(7200, "l")]), 0)

    def test_time_after_cd_belongs_to_the_new_directory(self):
        runs = [run(0, "cd b", cwd="/a"), run(300, "make", cwd="/a/b")]
        spans = [(s, cwd) for _, s, cwd in insights.hands_on(runs) if s]
        self.assertEqual(spans, [(300, "/a/b")])


    def test_saves_keep_an_editor_session_counting(self):
        runs = [run(3000, "nvim", secs=3000, cwd="/home")]
        life = [(NOW + t, "/proj") for t in (600, 1200, 1800, 2400)]
        spans = list(insights.hands_on(runs, life))
        self.assertEqual(sum(s for _, s, _ in spans), 3000)
        self.assertEqual(sum(s for _, s, c in spans if c == "/proj"), 3000)


class Crashes(unittest.TestCase):
    def test_gdb_is_only_suggested_when_a_core_is_left(self):
        gone = [signs.Crash(NOW + i * 60, "dwl", 11, False) for i in range(3)]
        kept = [c._replace(has_core=True) for c in gone]
        self.assertEqual(insights.crash_insights(gone)[0]["command"],
                         "coredumpctl info dwl")
        self.assertEqual(insights.crash_insights(kept)[0]["command"],
                         "coredumpctl gdb dwl")

    def test_processes_dying_together_are_one_crash(self):
        at_once = [signs.Crash(NOW + i / 10, "x", 11, True) for i in range(5)]
        self.assertEqual(insights.crash_insights(at_once), [])


class Store(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(store, "DB", pathlib.Path(tmp.name, "x/t.db"))
        patch.start()
        self.addCleanup(patch.stop)

    def test_events_outlive_their_source(self):
        store.remember("save", [(1, "/a"), (2, "/b")])
        self.assertEqual(store.remember("save", [(2, "/b"), (3, "/b")]),
                         [(1, "/a"), (2, "/b"), (3, "/b")])

    def test_two_recorders_make_one_row_a_minute(self):
        store.add_sample(125, {"cpu": 10})
        store.add_sample(170, {"cpu": 90})
        self.assertEqual([(r["at"], r["cpu"]) for r in store.samples(0)],
                         [(120, 10)])

    def test_time_without_a_recording_stays_empty(self):
        for at, cpu in ((0, 10), (60, 30), (240, 50)):
            store.add_sample(at, {"cpu": cpu})
        got = machine.series(store.samples(0), 299)
        self.assertEqual(got["values"]["cpu"]["avg"], [10, 30, None, None, 50])
        self.assertNotIn("gpu", got["values"])

    def test_steps_grow_with_the_period(self):
        store.add_sample(0, {"cpu": 10})
        store.add_sample(60, {"cpu": 30})
        got = machine.series(store.samples(0), 30 * 86400)
        self.assertLessEqual(len(got["values"]["cpu"]["avg"]), 301)
        self.assertEqual((got["values"]["cpu"]["avg"][0],
                          got["values"]["cpu"]["max"][0]), (20, 30))


class XP(unittest.TestCase):
    def past(self, runs=(), saves=(), commits=()):
        return insights.History(list(runs), [], list(saves),
                                {"/r": list(commits)}, {}, {}, {})

    def test_each_kind_of_work(self):
        past = self.past([run(i * 60, "l") for i in range(25)],
                         [(NOW + 9000, "/r")], [NOW + 9300, NOW + 9400])
        self.assertEqual(xp.score(past, [], NOW + 9999), {
            "commits": 10, "commands": 4, "hands-on time": 24 + 6,
            "coming back": 1, "CPU spikes": 0})
        self.assertEqual(sum(xp.score(past, [], NOW - 1).values()), 0)

    def test_spike_counts_once_it_is_over(self):
        def spikes(*cpu):
            rows = [{"at": NOW + at, "cpu": v} for at, v in cpu]
            return xp.score(self.past(), rows, NOW + 9999)["CPU spikes"]
        self.assertEqual(spikes((0, 90), (60, 95)), 0)
        self.assertEqual(spikes((0, 90), (60, 95), (120, 10)), 3)
        self.assertEqual(spikes((0, 90), (3600, 10)), 0)  # rda was off

    def duck(self, saved):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = pathlib.Path(tmp.name, "memory.json")
        path.write_text(json.dumps(saved))
        patch = mock.patch.object(state, "SAVE_PATH", str(path))
        patch.start()
        self.addCleanup(patch.stop)
        return state.Pet()

    def test_random_xp_is_dropped_and_the_name_kept(self):
        duck = self.duck({"name": "Bob", "xp": 4000, "level": 81, "form": "Elder"})
        self.assertEqual((duck.state["name"], duck.state["xp"], duck.state["level"],
                          duck.state["form"]), ("Bob", 0, 1, "Apprentice"))
        duck.set_xp(50)
        self.assertEqual((duck.state["level"], duck.xp_to_next()), (2, (0, 100)))
        duck.set_xp(2300)
        self.assertEqual((duck.state["level"], duck.state["form"],
                          duck.xp_to_next()), (10, "Elder", (50, 500)))
        duck.set_xp(2200)
        self.assertEqual(duck.state["xp"], 2300)
        duck.save()
        self.assertEqual(state.Pet().state["xp"], 2300)


class Activity(unittest.TestCase):
    def test_unknown_is_not_zero(self):
        def at(*day):
            return dt.datetime(*day, 12).timestamp()
        got = insights.activity([("a", [at(2026, 3, 2), at(2026, 3, 4)])],
                                dt.date(2026, 3, 1), at(2026, 3, 4))
        self.assertEqual(got["rows"][0]["counts"], [None, 1, 0, 1])
        got = insights.activity([("a", [at(2025, 12, 2)])],
                                dt.date(2025, 11, 1), at(2026, 3, 4))
        self.assertEqual((got["slots"][0], got["slots"][-1]),
                         ("2025-11", "2026-03"))
        self.assertEqual(got["rows"][0]["counts"], [None, 1, 0, 0, 0])


class Firefox(unittest.TestCase):
    def test_reads_while_firefox_holds_the_lock(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "places.sqlite")
            con = sqlite3.connect(path)
            con.executescript("""
                PRAGMA locking_mode = EXCLUSIVE; PRAGMA journal_mode = WAL;
                CREATE TABLE moz_places (id, url, title, rev_host);
                CREATE TABLE moz_historyvisits (place_id, visit_date, visit_type);
                INSERT INTO moz_places VALUES (1, 'https://docs.rs/x', 'x', 'sr.scod.');
                INSERT INTO moz_historyvisits VALUES (1, 5000000, 1), (1, 6000000, 9);
            """)
            self.assertEqual(firefox._load(path),
                             [firefox.Visit(5, "docs.rs", "https://docs.rs/x", "x")])
            con.close()

    def test_only_developer_sites_are_quoted(self):
        def seen(host, path):
            return [firefox.Visit(NOW - i * 86400, host, f"https://{host}{path}",
                                  "t") for i in range(9)]
        self.assertEqual(insights.browsing(seen("example.com", "/x"), 0, NOW), [])
        self.assertEqual(insights.browsing(seen("docs.google.com", "/x"), 0, NOW), [])
        self.assertEqual(insights.browsing(seen("docs.rs", "/"), 0, NOW), [])
        self.assertIn("9 different days", insights.browsing(
            seen("docs.rs", "/x?q=1#y"), 0, NOW)[0]["title"])


class Failures(unittest.TestCase):
    def test_closing_a_window_is_not_a_failure(self):
        self.assertFalse(insights.failed(run(0, "nvim", 129)))
        self.assertFalse(insights.failed(run(0, "make", 130)))
        self.assertTrue(insights.failed(run(0, "make", 2)))

    def test_ssh_drop_is_not_a_failed_connection(self):
        runs = [run(i * 9000, "ssh box", 255, 1800) for i in range(4)]
        self.assertEqual(insights.failures(runs), [])
        self.assertIn("4 ssh sessions", insights.dropped_sessions(runs)[0]["title"])
        quick = [run(i, "ssh box", 255, 2) for i in range(4)]
        self.assertEqual(insights.failures(quick)[0]["why"], "connection failed")

    def test_program_skips_assignments(self):
        self.assertEqual(insights.program("A=1 B=2 make x"), "make")
        self.assertEqual(insights.program("TOKEN=abc"), "TOKEN")


class Aliases(unittest.TestCase):
    def test_commands_with_secrets_are_never_shown(self):
        for cmd in ("curl -H 'Authorization: x' host", "mysql --password=hunter2",
                    "git clone https://me:pw@example.com/a"):
            self.assertEqual(insights.alias_ideas([run(i, cmd) for i in range(9)],
                                                  {}), [])


class Files(unittest.TestCase):
    def test_bad_lines_are_skipped(self):
        runs = runlog._parse_runs(["junk\n", "1\t2\n", "x\t1\t0\t/\tl\n",
                                   "100\t2000\t0\t/a\techo\tb\n"])
        self.assertEqual(runs, [runlog.Run(98, 100, 0, "/a", "echo\tb")])

    def test_no_log_yet(self):
        with mock.patch.object(runlog, "RUNLOG", pathlib.Path("/nope")):
            self.assertTrue(insights.report()["empty"])

    def test_repo_status(self):
        with tempfile.TemporaryDirectory() as d:
            def g(*a):
                subprocess.run(["git", "-C", d, "-c", "user.name=a", "-c",
                                "user.email=a@b.c", "-c",
                                "commit.gpgsign=false", *a],
                               check=True, capture_output=True)
            g("init")
            g("commit", "--allow-empty", "-m", "one")
            g("commit", "--allow-empty", "--amend", "-m", "two")
            pathlib.Path(d, "new").touch()
            state = git.repo_status(d)
            self.assertEqual((state["dirty"], len(state["commits"])), (1, 1))
            self.assertTrue(state["mine"])


if __name__ == "__main__":
    unittest.main()
