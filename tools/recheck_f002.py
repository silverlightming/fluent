"""Read the published F002 tables. No raw trajectories, writes or solver calls."""
import csv
import hashlib
import io
import json
from decimal import Decimal as D
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'results' / 'F002'
SOURCE = 'b28a6ff132d319cce6d70b5920ad75ae794841d7'
MODELS = ('noair', 'air5')


def load_data():
    manifest = json.loads((DATA / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['task'] != 'F002' or manifest['base_commit'] != SOURCE:
        raise ValueError('Unexpected F002 source')
    for name in ('summary.md', 'metrics.csv'):
        buf = (DATA / name).read_bytes()
        if manifest['files'][name] != {'bytes': len(buf), 'sha256': hashlib.sha256(buf).hexdigest()}:
            raise ValueError('Manifest mismatch: ' + name)
    rows = {}
    missing = 0
    for r in csv.DictReader(io.StringIO(buf.decode('utf-8'))):
        key = tuple(r[col] for col in ('metric', 'model', 'weight_pct', 'cohort', 'age_ms', 'unit'))
        if key in rows:
            raise ValueError('Duplicate metric: ' + str(key))
        values = [r[col] for col in ('vertical', 'horizontal', 'delta_h_minus_v')]
        if r['quality'] == 'unavailable':
            if any(values):
                raise ValueError('Unexpected value: ' + str(key))
            missing += 1
            rows[key] = None
            continue
        v, h, d = map(D, values)
        if abs(h - v - d) > D('0.000001'):
            raise ValueError('H-V mismatch: ' + str(key))
        rows[key] = (v, h)
    print('F002 verified. rows =', len(rows), 'unavailable =', missing)
    return rows


def main():
    rows = load_data()

    def pair(model, cohort, age='', metric='net'):
        return rows[metric, model, '5', cohort, str(age), 'pct']

    def diff(x):
        return x[1] - x[0]

    print('Net contrasts in percentage points. age_ms != clock_ms')
    print('cohort age_ms H-V(A) H-V(B) B-A(V) B-A(H) interaction')
    for cohort, age in [('first_all', 30), ('first_all', 40), ('early_all', 30),
                        ('early_all', 40), ('early_all', 50), ('clock80', '')]:
        a, b = (pair(m, cohort, age) for m in MODELS)
        print(cohort, age or '-', diff(a), diff(b), b[0]-a[0], b[1]-a[1], diff(b)-diff(a))
    print('At 80 ms clock. H-V of ever, back (ever and now inside), net in points')
    for m in MODELS:
        ever, back, net = (pair(m, 'clock80', metric=k) for k in ('ever', 'back', 'net'))
        for e, b, n in zip(ever, back, net):
            if abs(e-b-n) > D('0.000002'):
                raise ValueError('Endpoint accounting mismatch: ' + m)
        print(m, diff(ever), diff(back), diff(net))
    print('Table checks only. Event times and local occupancy require workstation records.')


if __name__ == '__main__':
    main()
