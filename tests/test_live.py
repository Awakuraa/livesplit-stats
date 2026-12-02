"""Tests for livesplit_live.py: time parsing, recording runs from a fake LiveSplit
server, and removing live records once LiveSplit has saved them in the .lss."""
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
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
    """A LiveSplit TCP server whose timer state the test sets by hand."""

    def __init__(self):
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
                    st = self.state
                    out = {"getcurrenttimerphase": st["phase"], "getsplitindex": str(st["idx"]),
                           "getcurrenttime": fmt_ls(st["time"]), "getlastsplittime": fmt_ls(st["last"]),
                           "getcurrentrealtime": fmt_ls(st["time"]), "getcurrentgametime": "-"}.get(line.decode())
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
