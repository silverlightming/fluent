"""Snapshot checks of the published reference tables only."""
import unittest

if __package__:
    from . import f010_archive as ref
else:
    import f010_archive as ref


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = ref.archive()

    def delta(self, key):
        v, h = self.rows[key]
        return h-v

    def test_continuous(self):
        for model, less in (("rebound", 3.60787931), ("reversible", 3.71042018)):
            label = "F001 "+model+" "
            v, h = self.rows[label+"add2_units"]
            self.assertAlmostEqual(100*(1-h/v), less)
            for first, added, total in zip(*(self.rows[label+k] for k in
                                            ("add1_units", "add2_units", "stock80_units"))):
                self.assertAlmostEqual(first+added, total)

    def test_wash(self):
        for model, lo, hi in (("noair", .94172, 1.11417), ("air5", .60720, 1.13944)):
            key = "F002 "+model+" "
            a, b = (self.delta(key+"stop_cohort_out40_"+k+"_pct") for k in ("lo", "hi"))
            self.assertAlmostEqual(a, lo, places=5)
            self.assertAlmostEqual(b, hi, places=5)
            removal = -self.delta(key+"remaining40_pct_of_stop")
            self.assertLess(a, removal)
            self.assertLess(removal, b)
            self.assertAlmostEqual(removal, -self.delta(key+"never40_pct_of_stop")
                                   - self.delta(key+"back_inside40_pct_of_stop"), places=5)
        v, h = self.rows["F002 air5 remaining80_pct_of_stop"]
        self.assertAlmostEqual(100*(1-h/v), 14.84511779)
        self.assertNotIn("F002 noair remaining80_pct_of_stop", self.rows)

    def test_integrals(self):
        self.assertAlmostEqual(self.delta("F005 noair wash_area_per_stop_ms"), -.17850243)
        self.assertAlmostEqual(self.delta("F005 air5 wash_area_per_stop_ms"), -.24390312)

    def test_age_and_direction(self):
        self.assertAlmostEqual(self.delta("F009 d75 all_net40_actual_pct"), 1.360791225)
        self.assertAlmostEqual(self.delta("F009 d75 all_escaped40_actual_pct"), -.339579971)
        self.assertAlmostEqual(self.delta("F009 d50 all_window_30to40_actual_pct"), .299883972)
        self.assertAlmostEqual(self.delta("F009 d75 neck_first_exit40_direction_pct"), 1.586510963)


if __name__ == "__main__":
    unittest.main()
