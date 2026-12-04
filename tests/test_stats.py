"""Tests for livesplit_stats.py on a hand-made .lss whose results are known.

tests/fixtures/sample.lss: 3 segments, 6 attempts.
  1  10 + 20 + 30 = 60   finished
  2  11                  reset in Level 2
  3   9 + 21 + 28 = 58   finished (PB)
  4                      reset in Level 1
  5  12 + 19 + 31 = 62   finished
  6  10 + 18             reset in Level 3
Game time is real time minus 0.5 s per segment.
"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import livesplit_stats as ls  # noqa: E402

SAMPLE = os.path.join(HERE, "fixtures", "sample.lss")


class ParsingAndFormatting(unittest.TestCase):
    def test_parse_time(self):
        self.assertEqual(ls.parse_time("00:01:02.5000000"), 62.5)
        self.assertEqual(ls.parse_time("1.02:03:04.5"), 93784.5)
        self.assertEqual(ls.parse_time("-00:00:01"), -1)
        self.assertIsNone(ls.parse_time(""))
        self.assertIsNone(ls.parse_time("nope"))

    def test_fmt_rounds_without_overflow(self):
        self.assertEqual(ls.fmt(59.996), "1:00.00")
        self.assertEqual(ls.fmt(3599.999), "1:00:00.00")
        self.assertEqual(ls.fmt(61.5), "1:01.50")
        self.assertEqual(ls.fmt(-2, signed=True), "-2.00")
        self.assertEqual(ls.fmt(None), "—")


class Analysis(unittest.TestCase):
    def setUp(self):
        ls.LANG = "en"

    def analyse(self, method="real", window=2):
        game, category, attempts, segments = ls.load_lss(SAMPLE, method)
        self.assertEqual((game, category), ("Test Game", "Any%"))
        return ls.analyse(attempts, segments, window)

    def test_summary(self):
        runs, ranked, S, segs = self.analyse()
        self.assertEqual(S["attempts"], 6)
        self.assertEqual(S["completed"], 3)
        self.assertAlmostEqual(S["rate"], 50)
        self.assertAlmostEqual(S["pb"], 58)
        self.assertAlmostEqual(S["worst"], 62)
        self.assertAlmostEqual(S["mean"], 60)
        self.assertAlmostEqual(S["median"], 60)
        self.assertAlmostEqual(S["stdev"], 2)
        self.assertAlmostEqual(S["sob"], 55)
        self.assertAlmostEqual(S["last_mean"], 60)  # last 2 finished: 58 and 62
        self.assertEqual([r["id"] for r in ranked], [3, 1, 5])

    def test_resets_and_segments(self):
        runs, ranked, S, segs = self.analyse()
        self.assertEqual([r["died_at"] for r in runs], [None, 1, None, 0, None, 2])
        self.assertEqual([s["resets"] for s in segs], [1, 1, 1])
        self.assertEqual([s["reached"] for s in segs], [6, 5, 4])
        self.assertEqual([s["gold"] for s in segs], [9, 18, 28])
        self.assertEqual([s["pb_seg"] for s in segs], [9, 21, 28])
        self.assertAlmostEqual(segs[0]["mean"], 10.4)  # 10, 11, 9, 12, 10
        self.assertAlmostEqual(segs[1]["loss_vs_gold"], 1.5)  # mean 19.5 - gold 18
        self.assertAlmostEqual(segs[2]["loss_vs_gold"], 89 / 3 - 28)

    def test_game_time(self):
        runs, ranked, S, segs = self.analyse("game")
        self.assertAlmostEqual(S["pb"], 56.5)
        self.assertAlmostEqual(S["sob"], 53.5)
        self.assertAlmostEqual(segs[1]["gold"], 17.5)

    def test_run_timed_only_in_real_time_is_not_a_game_time_reset(self):
        # attempt 5 (62 s) has no final Game Time, like a run done before load removal was set up
        with open(SAMPLE, encoding="utf-8") as f:
            xml = f.read().replace("<RealTime>00:01:02.0000000</RealTime><GameTime>00:01:00.5000000</GameTime>",
                                   "<RealTime>00:01:02.0000000</RealTime>")
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "realonly.lss")
            with open(path, "w", encoding="utf-8") as f:
                f.write(xml)
            game, category, attempts, segments = ls.load_lss(path, "game")
        runs, ranked, S, segs = ls.analyse(attempts, segments, 10)
        self.assertEqual([s["resets"] for s in segs], [1, 1, 1])
        self.assertEqual((S["completed"], S["finished"]), (2, 3))  # 2 with a game time, 3 finished
        self.assertAlmostEqual(S["rate"], 50)


class Outputs(unittest.TestCase):
    def test_csv_and_report(self):
        ls.LANG = "en"
        game, category, attempts, segments = ls.load_lss(SAMPLE, "real")
        runs, ranked, S, segs = ls.analyse(attempts, segments, 10)
        with tempfile.TemporaryDirectory() as d:
            ls.write_csv(d, runs, segs, segments)
            with open(os.path.join(d, "runs.csv"), encoding="utf-8-sig") as f:
                lines = f.read().splitlines()
            self.assertEqual(lines[0], "attempt;date;finished;final_time_s;final_time;rank;reset_in_segment;Level 1;Level 2;Level 3")
            self.assertEqual(len(lines), 7)
            self.assertTrue(lines[3].startswith("3;2026-01-10 18:10:00;yes;58.000;58.00;1;"))
            path = ls.write_html(d, SAMPLE, "real", 10)
            with open(path, encoding="utf-8") as f:
                html = f.read()
            self.assertIn("window.LS_EMBED", html)
            self.assertNotIn("</Run>", html.split("window.LS_EMBED", 1)[1].split("</script>", 1)[0])


if __name__ == "__main__":
    unittest.main()
