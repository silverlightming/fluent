"""Offline F012 checks. Synthetic step ledgers exist only in temporary storage."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

if __package__:
    from . import f012 as m
else:
    import f012 as m


class Four(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.src = Path(folder.name)
        self.water = m.references()[1]

    def make(self, d, side, *, glitch=None):
        name = f'd{d:03}'
        path = self.src / f'{side}_{name}.csv'
        with path.open('w',newline='') as f:
            w = csv.writer(f)
            w.writerow(m.f011.FIELDS)
            for i in range(1441):
                if glitch == 'gap' and i == 1100:
                    continue
                t = i*.25
                released = min(t,240)/40
                ml = (self.water['production'][side]*min(t,240)/240 +
                      self.water['wash'][side]*max(t-240,0)/120)
                if glitch == 'water' and i == 1011:
                    ml += .001
                if glitch == 'total':
                    ml *= 1.01
                inventory = min(released, 1 if side=='V' else (.99 if d==20 else .88))
                elapsed = t-240
                cutoff = 65 if side=='V' else (63 if d==20 else 35)
                if glitch == 'empty' or elapsed >= cutoff:
                    inventory = 0
                if glitch == 'return' and elapsed == 72:
                    inventory = .2
                if glitch == 'late' and elapsed < 81 and elapsed > 0:
                    inventory = .2
                tag = 'H' if glitch == 'side' else side
                actual = d*1e-6 if glitch != 'diameter' else d
                w.writerow([tag,name,actual,t,released,inventory,released-inventory,
                            .1 if glitch=='loss' and i==991 else 0,0,inventory/2,ml])

    def pairs(self):
        for d in (20,100):
            for s in m.SIDES:
                self.make(d,s)

    def test_anchors(self):
        report = m.compare()
        a,b = (report['by_um'][d] for d in (50,75))
        self.assertFalse(a['continuous_screen_only'])
        self.assertTrue(b['continuous_screen_only'])
        self.assertAlmostEqual(a['stock_ms']['H_minus_V'], -1.25336627411)
        self.assertAlmostEqual(b['auc_ms']['H'], 29.65352935353)
        self.assertEqual(a['t90_ms']['H_minus_V'], -10.25)
        self.assertEqual(b['t90_delta_bounds_ms'], [-19.25,-18.75])
        self.assertIsNone(report['four_size_trend'])

    def test_independent_pairs(self):
        self.pairs()
        self.assertIsNone(m.compare(self.src)['four_size_trend'])
        r = m.compare(self.src,True)
        json.dumps(r,sort_keys=True,allow_nan=False)
        self.assertAlmostEqual(r['by_um'][20]['stock_ms']['V'],40)
        self.assertAlmostEqual(r['by_um'][100]['stock_ms']['H'],35.2)
        self.assertTrue(r['four_size_trend']['stock_ms']['strictly_decreasing'])
        self.assertEqual(r['four_size_trend']['t90_ms']['separated_decreases'],[True]*3)
        self.assertEqual(r['four_size_trend']['t90_ms']['end_change_ms'],-28)

    def test_unpaired_and_partial(self):
        self.make(100,'V')
        with self.assertRaisesRegex(ValueError,'missing side'):
            m.compare(self.src)
        self.make(100,'H',glitch='empty')
        r = m.compare(self.src,True)
        self.assertIsNone(r['four_size_trend'])
        self.assertIsNone(r['by_um'][100]['auc_ms']['H_minus_V'])

    def test_reentry_and_censoring(self):
        self.pairs()
        self.make(20,'H',glitch='return')
        r = m.compare(self.src, True)
        self.assertEqual(r['by_um'][20]['t90_ms']['H'],72.25)
        self.assertFalse(r['by_um'][20]['wash_screen_only'])
        self.assertFalse(r['four_size_trend']['t90_ms']['all_H_lower'])
        self.make(100,'V',glitch='late')
        r = m.compare(self.src, True)
        self.assertIsNone(r['by_um'][100]['t90_ms']['H_minus_V'])
        self.assertIsNone(r['four_size_trend']['t90_ms'])
        self.assertIsNotNone(r['four_size_trend']['auc_ms'])

    def test_reject_bad_ledgers(self):
        self.make(20,'H')
        for glitch in ('side','diameter','gap','loss'):
            self.make(20,'V',glitch=glitch)
            with self.subTest(glitch=glitch), self.assertRaises(ValueError):
                m.compare(self.src)

    def test_water_diagnostics(self):
        self.pairs()
        for glitch in ('water','total'):
            self.make(100,'H',glitch=glitch)
            r = m.compare(self.src,True)
            self.assertFalse(r['same_trace'])
            self.assertIsNone(r['four_size_trend'])
            self.assertIn(100,r['by_um'])
        self.make(20,'H',glitch='total')
        r = m.compare(self.src)
        self.assertTrue(r['same_trace'])
        self.assertGreater(r['max_abs_supply_minus_F010_ml'],.29)
        self.assertIsNone(r['four_size_trend'])


if __name__ == '__main__':
    unittest.main()
