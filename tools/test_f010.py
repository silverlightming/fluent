"""Synthetic F010 tests. No generated history is a physical result."""
import csv
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import f010 as f
else:
    import f010 as f


class Cycle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def trace(self, name, peak, stop=240, end=360, dt=.25, perturb=None):
        path = self.base / (name + ".csv")
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow((*f.FIELDS, *f.OPTIONAL))
            for j in range(round(end/dt)+1):
                t = j*dt
                total = min(t, stop)/40
                inside = min(total, peak)*max(0., 1-max(t-stop, 0)/80)
                vals = [t, total, inside, 0, total-inside, 0, inside/4, t/12]
                if perturb and j == 10:
                    perturb(vals)
                writer.writerow(vals)
        return path

    def test_continuous_and_wash(self):
        v, h = self.trace("v", 1.), self.trace("h", .75)
        out = f.paired(v, h)
        self.assertEqual(len(out["production"]), 6)
        self.assertTrue(out["last_three"]["passed"])
        self.assertEqual(out["last_three"]["min_h_lower_pct"], 100)
        self.assertEqual(out["production"][-1]["delta_mean_ms"], -10)
        self.assertEqual(out["production"][-1]["V"]["deep15_ms"], 10)
        self.assertAlmostEqual(out["production"][0]["V"]["mean_ms"], 20.125)
        for side in ("V","H"):
            # Different stop loads but identical normalized kinetics.
            x = out["wash_"+side]
            self.assertEqual(x["r40_pct"], 50)
            self.assertEqual(x["t50"]["first_ms"], 40)
            self.assertEqual(x["t90"]["held_from_ms"], 72)
            self.assertEqual(x["t90"]["confirmed_ms"], 112)
            self.assertAlmostEqual(x["auc_ms"], 39.875)
            self.assertEqual(len(out["volume_"+side]), 3)
            self.assertEqual(out["volume_"+side][0]["lag_ms"], 40)

    def test_halfstep(self):
        p = self.trace("v", 1, dt=.125)
        x = f.paired(p, p, dt=.125)
        self.assertEqual(x["wash_V"]["t90"]["confirmed_ms"], 112)
        self.assertEqual(x["production"][-1]["tie_pct"], 100)

    def test_no_wash_or_no_plateau(self):
        p = self.trace("v", 2, stop=80, end=80)
        x = f.paired(p, p, stop=80)
        self.assertIsNone(x["wash_V"])
        self.assertIsNone(x["last_three"])
        p = self.trace("h", 6)
        self.assertFalse(f.paired(p,p)["last_three"]["passed"])

    def test_recross_and_censor(self):
        # 160 points cover only 159 intervals. Recovery restarts confirmation.
        r = [1., .10, .11] + [.09]*160
        a = f.threshold(r, .1, .25)
        self.assertEqual(a["first_ms"], .25)
        self.assertIsNone(a["held_from_ms"])
        b = f.threshold(r+[.1], .1, .25)
        self.assertEqual(b["held_from_ms"], .75)
        self.assertEqual(b["confirmed_ms"], 40.75)
        self.assertIsNone(f.threshold([1.]*800, .1, .25)["first_ms"])
        self.assertEqual(f.wash([{"inside":0}]*2,.25)["status"], "empty_at_stop")
        x = f.wash([{"inside":1},{"inside":1.1}], .25)
        self.assertAlmostEqual(x["end_remaining_pct"],110)

    def test_reject_bad_ledger(self):
        v = self.trace("v", 1.)
        for column, value in [(0, 5), (1, .125), (2, .7), (3,-.01), (4, float("nan")),
                              (5,.01), (6,.8), (7,0)]:
            p = self.trace("bad", 1., perturb=lambda row: row.__setitem__(column, value))
            with self.subTest(column=column), self.assertRaises(ValueError):
                f.paired(v, p)
        with self.assertRaises(ValueError):
            f.paired(v, self.trace("short",1.,end=320))
        with self.assertRaises(ValueError):
            f.paired(v, v, stop=230)
        with self.assertRaises(ValueError):
            f.paired(v, v, dt=10.)

    def test_phase_drift(self):
        # Equal cycle means and end inventories can mask a large phase change.
        rows = [{"inside":1.} for _ in range(3*160+1)]
        rows[161]["inside"] = 1.5
        rows[162]["inside"] = .5
        a = f.turn(rows, 2, 160)
        self.assertEqual(a["drift_pct"], 0.)
        self.assertAlmostEqual(a["phase_l1_pct"], 100/160)
        self.assertEqual(f.longest([1,1,0,1,1,1,0]), 3)


if __name__ == "__main__":
    unittest.main()
