"""Offline F009 checks. Synthetic pairs are tests only."""
import unittest

if __package__:
    from . import f009 as f
else:
    import f009 as f


class Review(unittest.TestCase):
    def test_archive(self):
        rows = f.reference()
        self.assertEqual(len(rows["first_neck","sleeve"]), 41)
        x = f.split(*rows["first_all","first_exit"][-1])
        self.assertAlmostEqual(x["total"], .436989888)
        self.assertAlmostEqual(x["particle"], .668121949)
        self.assertEqual(sum(r[3]>r[0] for r in rows["first_all","first_exit"]), 29)

    def test_time_order(self):
        self.assertEqual(f.first_hit(27, 28, 30), 1)
        self.assertEqual(f.first_hit(30, None, 30), 1)
        self.assertEqual(f.first_hit(None, 31, 30), 0)
        self.assertEqual(f.first_hit(31, None, 30), 0)
        self.assertIsNone(f.first_hit(29, 29, 30))
        self.assertIsNone(f.first_hit(None, 29, 30))
        with self.assertRaises(ValueError):
            f.first_hit(float("nan"), None, 30)

    def test_original_denominator(self):
        pairs = [(1, 6, 0, 1), (2, 2, None, 0), (3, 1, 1, None),
                 (4, 1, None, None), (5, 0, 1, 0)]
        b = f.event_bounds(iter(pairs), expected_count=5, expected_mass=10)
        self.assertEqual(b.unresolved_pct, (30, 20))
        self.assertEqual(b.lower_pair, (40, 60))
        self.assertEqual(b.upper_pair, (10, 80))
        self.assertEqual(b.interval_pp, (20, 70))
        for v,h,interval in [(1,0,(-100,-100)),(None,None,(-100,100)),(0,None,(0,100))]:
            r = f.event_bounds([(5, 1e-20, v, h)], expected_count=1, expected_mass=1e-20)
            self.assertEqual(r.interval_pp, interval)

    def test_invalid(self):
        p = [(0,1,1,0)]
        for pairs in [p+p, p, p+[(1,-1,0,0)], p+[(1,2,0,0)], p+[(1,1,2,0)]]:
            with self.assertRaises(ValueError):
                f.event_bounds(pairs, expected_count=2, expected_mass=2)

    def test_size_contrast(self):
        a = f.size_effect((2,4,3,5), (1,4,3,7))
        self.assertEqual((a["on_v"], a["on_h"]), (1,2))
        self.assertEqual(a["particle"], 1.5)
        self.assertEqual(a["total"], a["particle"]+a["water"])
        self.assertEqual(a["interaction"], 1)


if __name__ == "__main__":
    unittest.main()
