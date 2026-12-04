"""Tests for livesplit_live.py: time parsing, recording runs from a fake LiveSplit
server, removing live records once LiveSplit has saved them in the .lss, and the
local web server."""
import http.client
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import livesplit_live as live  # noqa: E402

SAMPLE = os.path.join(HERE, "fixtures", "sample.lss")


def fmt_ls(v):
    """Formats a time the way LiveSplit's server does (hundredths, '-' for none)."""
    if v is None:
        return "-"
    m, s = divmod(v, 60)
    return f"{int(m)}:{s:05.2f}" if m else f"{s:.2f}"


class FakeLiveSplit:
    """A LiveSplit TCP server whose timer state the test sets by hand.

    names: the splits LiveSplit has open (None: a version without getcurrentsplitname).
    game_offset: when set, LiveSplit compares against Game Time, which runs this many
        seconds behind real time; getcurrenttime then reports game time.
    hang: when True, commands get no answer, like LiveSplit stuck behind a dialog.
    """

    def __init__(self, names=("Level 1", "Level 2", "Level 3"), game_offset=None):
        self.names = list(names) if names is not None else None
        self.game_offset = game_offset
        self.hang = False
        self.state = {"phase": "NotRunning", "idx": -1, "time": 0.0, "last": None}
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen()
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self.handle, args=(c,), daemon=True).start()

    def handle(self, c):
        buf = b""
        with c:
            while True:
                d = c.recv(1024)
                if not d:
                    return
                buf += d
                while b"\r\n" in buf:
                    line, buf = buf.split(b"\r\n", 1)
                    if self.hang:
                        continue
                    st = self.state
                    game = None if self.game_offset is None else max(0.0, st["time"] - self.game_offset)
                    out = {"getcurrenttimerphase": st["phase"], "getsplitindex": str(st["idx"]),
                           "getcurrenttime": fmt_ls(st["time"] if game is None else game),
                           "getlastsplittime": fmt_ls(st["last"]),
                           "getcurrentrealtime": fmt_ls(st["time"]), "getcurrentgametime": fmt_ls(game)}
                    if self.names is not None:
                        i = st["idx"]
                        out["getcurrentsplitname"] = self.names[i] if 0 <= i < len(self.names) else "-"
                    out = out.get(line.decode())
                    if out is not None:
                        c.sendall((out + "\r\n").encode())

    def set(self, phase, idx=-1, time=0.0, last=None):
        self.state = {"phase": phase, "idx": idx, "time": time, "last": last}

    def close(self):
        self.srv.close()


class Parsing(unittest.TestCase):
    def test_parse_time(self):
        self.assertAlmostEqual(live.parse_time("1:23:45.67"), 5025.67)
        self.assertAlmostEqual(live.parse_time("23:45,67"), 1425.67)
        self.assertAlmostEqual(live.parse_time("−0.50"), -0.5)
        self.assertAlmostEqual(live.parse_time("1.02:03:04.5"), 93784.5)
        self.assertAlmostEqual(live.parse_time("00:01:02.1234567"), 62.1234567)
        self.assertIsNone(live.parse_time("-"))
        self.assertIsNone(live.parse_time(""))

    def test_versions(self):
        self.assertGreater(live.vtuple("v1.10.0"), live.vtuple("1.9.3"))
        self.assertEqual(live.vtuple("v1.3.0"), live.vtuple("1.3.0"))
        self.assertEqual(live.vtuple(None), ())

    def test_fmt(self):
        self.assertEqual(live.fmt(59.996), "1:00.00")


class Base(unittest.TestCase):
    def setUp(self):
        live.LANG = "en"
        self.dir = tempfile.mkdtemp()
        self.lss = os.path.join(self.dir, "sample.lss")
        shutil.copy(SAMPLE, self.lss)
        self.store = os.path.join(self.dir, "sample.live.json")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def tracker(self, port=1):
        return live.Tracker(self.lss, self.store, live.LiveSplit("127.0.0.1", port), "real")

    def play(self, steps, **fake):
        """Plays timer states on a fake LiveSplit; returns the tracker."""
        ls = FakeLiveSplit(**fake)
        tr = self.tracker(ls.port)
        try:
            for step in steps:
                ls.set(*step)
                tr.tick()
        finally:
            tr.ls.close()
            ls.close()
        return tr


FULL_RUN = [("NotRunning",), ("Running", 0, 1.0), ("Running", 1, 10.2, 10.0),
            ("Running", 2, 30.3, 30.0), ("Ended", 3, 60.0, 60.0), ("NotRunning",)]


class Recording(Base):
    def test_finished_run_and_reset(self):
        ls = FakeLiveSplit()
        try:
            tr = self.tracker(ls.port)
            steps = [
                ("NotRunning",), ("Running", 0, 1.0), ("Running", 1, 10.2, 10.0),
                ("Running", 2, 30.3, 30.0), ("Ended", 3, 60.0, 60.0), ("NotRunning",),
                ("Running", 0, 1.0), ("Running", 1, 11.4, 11.0), ("NotRunning",),
            ]
            for step in steps:
                ls.set(*step)
                tr.tick()
                if step[:2] == ("Running", 1):
                    self.assertEqual(tr.status["last_split"], step[3])
            self.assertEqual(len(tr.records), 2)
            done, reset = tr.records
            self.assertEqual(done["final"], 60.0)
            self.assertEqual(done["segs"], [10.0, 20.0, 30.0])
            self.assertEqual(done["method"], "real")
            self.assertIsNone(reset["final"])
            self.assertEqual(reset["died"], 1)
            self.assertEqual(reset["segs"], [11.0])
            with open(self.store, encoding="utf-8") as f:
                self.assertEqual(len(json.load(f)), 2)
        finally:
            tr.ls.close()
            ls.close()

    def test_unsplit_after_end_cancels_the_run(self):
        ls = FakeLiveSplit()
        try:
            tr = self.tracker(ls.port)
            for step in [("NotRunning",), ("Running", 0, 1.0), ("Running", 1, 10.0, 10.0), ("Running", 2, 30.0, 30.0),
                         ("Ended", 3, 60.0, 60.0), ("Running", 2, 61.0, 30.0)]:
                ls.set(*step)
                tr.tick()
            self.assertEqual(tr.records, [])
        finally:
            tr.ls.close()
            ls.close()


    def test_run_picked_up_after_its_first_split(self):
        # run 1 is at Level 3; at the next look a new run has started and already split Level 1 at 10 s
        tr = self.play([("NotRunning",), ("Running", 0, 1.0), ("Running", 2, 40.0, 30.0),
                        ("Running", 1, 12.0, 10.0), ("Running", 2, 30.5, 30.0), ("Ended", 3, 60.0, 60.0)])
        self.assertEqual(tr.records[0]["died"], 2)
        run = tr.records[1]
        self.assertEqual(run["segs"], [None, 20.0, 30.0])
        self.assertEqual(run["final"], 60.0)
        self.assertTrue(run["partial"])

    def test_attached_while_a_run_is_in_progress(self):
        tr = self.play([("Running", 1, 15.0, 10.0), ("Running", 2, 31.0, 30.0), ("Ended", 3, 60.0, 60.0)])
        self.assertEqual(tr.records[0]["segs"], [None, 20.0, 30.0])
        self.assertTrue(tr.records[0]["partial"])

    def test_game_time_is_detected(self):
        tr = self.play([("NotRunning",), ("Running", 0, 5.0), ("Running", 1, 12.0, 8.0),
                        ("Running", 2, 30.0, 26.0), ("Ended", 3, 58.0, 56.0)], game_offset=2.0)
        self.assertEqual(tr.records[0]["method"], "game")
        self.assertEqual(tr.records[0]["final"], 56.0)

    def test_old_livesplit_without_split_names_still_records(self):
        tr = self.play(FULL_RUN, names=None)
        self.assertEqual(len(tr.records), 1)
        self.assertIs(tr.has_names, False)

    def test_other_splits_are_not_recorded(self):
        tr = self.play(FULL_RUN, names=["Asylum", "Burg", "Kiln"])
        self.assertEqual(tr.records, [])
        self.assertEqual(tr.status["foreign"], {"kind": "name", "got": "Asylum", "want": "Level 1"})

    def test_splits_with_more_segments_are_not_recorded(self):
        tr = self.play([("NotRunning",), ("Running", 0, 1.0), ("Running", 1, 10.0, 10.0), ("Running", 2, 20.0, 20.0),
                        ("Running", 3, 30.0, 30.0), ("Running", 4, 40.0, 40.0), ("Ended", 5, 50.0, 50.0), ("NotRunning",)],
                       names=["Level 1", "Level 2", "Level 3", "Bonus 1", "Bonus 2"])
        self.assertEqual(tr.records, [])
        self.assertEqual(tr.status["foreign"]["kind"], "count")

    def test_a_store_that_cant_be_written_keeps_one_copy(self):
        ls = FakeLiveSplit()
        tr = self.tracker(ls.port)
        tr.store = os.path.join(self.dir, "missing", "sample.live.json")  # folder doesn't exist: writing fails
        try:
            for step in FULL_RUN[:-1] + [("Ended", 3, 60.0, 60.0)] * 3:
                ls.set(*step)
                tr.tick()  # must not raise
            self.assertEqual(len(tr.records), 1)
            self.assertEqual(tr.status["store_error"], tr.store)
            os.makedirs(os.path.dirname(tr.store))
            for step in [("NotRunning",), ("Running", 0, 1.0), ("Running", 1, 11.0, 11.0), ("NotRunning",)]:
                ls.set(*step)
                tr.tick()
            self.assertIsNone(tr.store_error)
            with open(tr.store, encoding="utf-8") as f:
                self.assertEqual(len(json.load(f)), 2)
        finally:
            tr.ls.close()
            ls.close()


class Connection(Base):
    def wait(self, tr, cond, seconds=8):
        end = time.time() + seconds
        while time.time() < end:
            if cond(tr.status):
                return True
            time.sleep(0.1)
        return False

    def test_stuck_livesplit_is_reported_as_busy(self):
        ls = FakeLiveSplit()
        tr = self.tracker(ls.port)
        tr.start()
        try:
            self.assertTrue(self.wait(tr, lambda st: st.get("connected")))
            ls.hang = True
            self.assertTrue(self.wait(tr, lambda st: st.get("busy")))
        finally:
            tr.stopped = True
            ls.close()

    def test_missing_livesplit_is_not_busy(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()  # nothing listens there
        tr = self.tracker(port)
        tr.start()
        try:
            self.assertTrue(self.wait(tr, lambda st: st.get("connected") is False and "busy" in st))
            self.assertFalse(tr.status["busy"])
        finally:
            tr.stopped = True


class WebServer(Base):
    def test_only_requests_for_this_pc_are_answered(self):
        tr = self.tracker()
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        srv = live.Server(("127.0.0.1", port), live.make_handler(tr, "sample.lss", port))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def get(path, host):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c.request("GET", path, headers={"Host": host})
                r = c.getresponse()
                return r.status, r.read()
            status, body = get("/", f"localhost:{port}")
            self.assertEqual(status, 200)
            self.assertIn(b"LS_LIVE", body)
            status, body = get("/api/data", f"127.0.0.1:{port}")
            self.assertEqual(status, 200)
            self.assertIn("Test Game", json.loads(body)["lss"])
            self.assertEqual(get("/api/data", f"evil.example:{port}")[0], 403)
        finally:
            srv.shutdown()
            srv.server_close()


class Dedupe(Base):
    def test_saved_runs_are_removed_even_with_clock_drift(self):
        rec = lambda uid, started, final, segs, died: {"uid": uid, "started": started, "method": "real",
                                                        "final": final, "segs": segs, "died": died, "partial": False}
        records = [
            rec(1, "2026-01-11T20:03:04.000000Z", 62.01, [12.0, 19.0, 31.01], None),  # attempt 5, 4 s of drift
            rec(2, "2026-01-11T20:10:00.000000Z", 59.0, [10.0, 19.0, 30.0], None),    # not saved yet
            rec(3, "2026-01-10T18:12:00.000000Z", None, [11.0], 1),                     # attempt 2, 7 min of drift
            rec(4, "2026-01-11T20:00:20.000000Z", None, [], 0),                         # attempt 4
            rec(5, "2026-01-11T20:30:00.000000Z", None, [10.5], 1),                     # not saved yet
        ]
        with open(self.store, "w", encoding="utf-8") as f:
            json.dump(records, f)
        tr = self.tracker()
        self.assertEqual([r["uid"] for r in tr.records], [2, 5])

    def test_a_saved_attempt_matches_only_one_record(self):
        rec = {"started": "2026-01-11T20:03:00.000000Z", "method": "real", "final": 62.0, "segs": [12.0, 19.0, 31.0],
               "died": None, "partial": False}
        with open(self.store, "w", encoding="utf-8") as f:
            json.dump([{**rec, "uid": 1}, {**rec, "uid": 2}], f)
        tr = self.tracker()
        self.assertEqual(len(tr.records), 1)


if __name__ == "__main__":
    unittest.main()
