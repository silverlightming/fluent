"""Offline unit checks for F007, no workstation records or solver needed."""
import unittest
if __package__:
    from .f007 import Step, anchor_trial, balance, renewal, snapshot
else:
    from f007 import Step, anchor_trial, balance, renewal, snapshot


class F007(unittest.TestCase):
    def test_different_clocks(self):
        # V has more early feed. Truncate both at 3, splitting V's late bin.
        v = [Step(0, 1, 2, 1, .25), Step(1, 3, 2, 1, 1)]
        h = [Step(0, 1, 1, 2, 0), Step(1, 3, 2, 2, 2)]
        a,b = renewal(v,h,3)
        self.assertAlmostEqual(a["old_ms"], .75)
        self.assertAlmostEqual(b["old_ms"], 1.)
        self.assertAlmostEqual(a["dose_kept_pct"], 75)
        self.assertAlmostEqual(a["old_dose_pct"], 50)
        self.assertAlmostEqual(b["old_dose_pct"], 100/3)
        self.assertAlmostEqual(b["liquid_ratio"], 2.)
        self.assertAlmostEqual(b["fresh_ratio"] + b["old_ratio"], b["liquid_ratio"])

    def test_reject_unmatched(self):
        v = [Step(0, 1, 1, 2, 1), Step(1, 2, 1, 2, 2)]
        for h in [[], v[:1], v[::-1], [v[0], Step(1.5,2,1,1,1)],
                  [Step(0,2,1,1,1)], [v[0],Step(1,2,1,1,1.01)],
                  [v[0],Step(1,2,1,0,0)], [Step(0,1,0,1,0),Step(1,2,0,1,1)]]:
            with self.assertRaises(ValueError):
                renewal(v,h,2)

    def test_air_stock_is_not_exit(self):
        b = balance(10,14,6,2)
        self.assertEqual(b["residual"], 0.)
        self.assertAlmostEqual(b["out_in"], 1/3)
        self.assertEqual(balance(3,0,0,2,-1)["residual"], 0)
        self.assertIsNone(balance(3,1,0,2)["out_in"])

    def test_frame_weights(self):
        # Equal liquid mass, different geometric volume. Threshold ties are explicit.
        x = snapshot([(1, .9, .10, .1, .01), (3, .9, .05, .50, .2)])
        self.assertAlmostEqual(x["air_pct"], 6.25)
        self.assertEqual(x["rich_pct"], 25.)
        self.assertAlmostEqual(x["fresh"], .54)
        for name in ("old_zone_pct","slow_pct","old_slow_pct","rich_old_slow_pct"):
            self.assertEqual(x[name],50.)

    def test_missing(self):
        x = snapshot([(1,1,None,.3,None)])
        self.assertEqual(x["fresh"],.3)
        for name in ("rich_pct","old_slow_pct","rich_old_slow_pct"):
            self.assertIsNone(x[name])
        self.assertIsNone(snapshot([(1,0,1,None,None)])["slow_pct"])
        self.assertIsNone(snapshot([(1,1,0,None,.02)])["fresh"])
        with self.assertRaises(ValueError):
            snapshot([(1,1,-.01,.1,0)])

    def test_anchors(self):
        self.assertAlmostEqual(anchor_trial(20,70,1),30.5)
        self.assertLess(anchor_trial(20,70,1,.01),30.5)
        self.assertGreater(anchor_trial(20,70,1,-.01),30.5)
        with self.assertRaises(ValueError):
            anchor_trial(75,70,.95)


if __name__ == "__main__":
    unittest.main()
