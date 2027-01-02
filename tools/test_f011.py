"""Offline F011 synthetic-ledger tests. All generated files stay in temp folders."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import f011 as m
else:
    import f011 as m


class Seven(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.src = cls.root / 'ledgers'
        cls.src.mkdir()
        cls.weights = m.plan()
        for side in ('V','H'):
            for name,(d,w) in cls.weights.items():
                with (cls.src / f'{side}_{name}.csv').open('w', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(m.FIELDS)
                    for i in range(1441):
                        t = i*.25
                        issued = min(t,240)/40*w
                        # b04 stays four times as long in production. In H it clears
                        # later than the remaining bins. This tests nonlinear mixing.
                        inside = min(issued,w*(4 if name=='b04' else 1))
                        change = 60 if side=='V' else 70 if name=='b04' else 20
                        if t >= 240+change:
                            inside = 0.
                        writer.writerow([side,name,d,t,issued,inside,issued-inside,
                                         0,0,inside/2,t*(5 if side=='V' else 4.99)/60])

    def test_reference(self):
        self.assertEqual(list(self.weights),['b%02d'%i for i in range(1,8)])
        self.assertEqual(sorted(b for g in m.GROUPS for b in g),list(self.weights))
        self.assertAlmostEqual(sum(v[1] for v in self.weights.values()),1.,places=12)
        self.assertAlmostEqual(m.li.quantile(.5,3),43.4873783,places=6)
        self.assertAlmostEqual(self.weights['b04'][0]*1e6,42.390854,places=6)
        self.assertAlmostEqual(self.weights['b04'][1],.233448122881,places=10)
        self.assertEqual(m.BATCHES*124*len(self.weights),833280)

    def test_weighted_stop_before_ratios_and_thresholds(self):
        dest = self.root/'mixed'
        r = m.mix(self.src, dest)
        w = self.weights['b04'][1]
        self.assertEqual(r,json.loads((dest/'checks.json').read_text()))
        self.assertEqual(r['H_minus_V_ms']['t90'],10)
        self.assertEqual(r['H_minus_V_ms']['t90_sampling_interval'],[9.75,10.25])
        self.assertAlmostEqual(r['mix']['wash_H']['r40_pct'],400*w/(1+3*w))
        self.assertAlmostEqual(r['mix']['wash_V']['wash_ml'],10)
        self.assertAlmostEqual(r['mix']['wash_H']['wash_ml'],9.98)
        self.assertAlmostEqual(r['mix']['wash_V']['auc_ms'],59.75)
        self.assertAlmostEqual(r['mix']['production'][-1]['V']['mean_ms'],40*(1+3*w))
        self.assertAlmostEqual(r['H_minus_V_ms']['mean_last3'],0)
        self.assertEqual(r['mix']['wash_H']['t90']['confirmed_ms'],110)
        self.assertEqual(m.f010.read(dest/'V_mix.csv',240,.25)[-1]['issued'],6.)
        with self.assertRaises(ValueError):
            m.mix(self.src, dest)

    def test_reject_wrong_bin_clock_weight_or_mass(self):
        path = self.src/'V_b01.csv'
        original = path.read_text().splitlines()
        for key,val in [('side','H'),('bin_id','b02'),('diameter_m','27.326'),
                        ('time_ms','0.5'),('inside','0.1'),('issued','0.00625'),
                        ('old80','nan'),('outer','-0.1'),('supply_ml','0.025')]:
            with self.subTest(key=key), tempfile.TemporaryDirectory() as d:
                changed = original.copy()
                row = changed[1].split(',')
                row[m.FIELDS.index(key)] = val
                changed[1] = ','.join(row)
                bad = Path(d)/'test.csv'
                scratch = Path(d)/'scratch'
                scratch.mkdir()
                bad.write_text('\n'.join(changed))
                with self.assertRaises(ValueError):
                    m.one(bad,'V','b01',*self.weights['b01'],scratch)

    def test_missing_bin_or_incomplete_window(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            with self.assertRaises(FileNotFoundError):
                m.mix(directory,directory/'out')
            self.assertFalse((directory/'out').exists())
            cut = directory/'V_b01.csv'
            cut.write_text('\n'.join((self.src/cut.name).read_text().splitlines()[:-1]))
            with self.assertRaisesRegex(ValueError,'incomplete'):
                m.mix(directory,directory/'out')
            self.assertFalse((directory/'out').exists())

    def test_cross_bin_water_disagreement(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            for path in self.src.glob('V_*.csv'):
                (directory/path.name).write_bytes(path.read_bytes())
            path = directory/'V_b04.csv'
            rows = path.read_text().splitlines()
            rows[-1] = rows[-1].rsplit(',',1)[0]+',30.02'
            path.write_text('\n'.join(rows))
            with self.assertRaisesRegex(ValueError,'supply traces differ'):
                m.mix(directory,directory/'out')
            self.assertFalse((directory/'out').exists())


if __name__ == '__main__':
    unittest.main()
