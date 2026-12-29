"""Reconcile the archived F002 and F003 tables. No workstation records are read."""
import csv
import hashlib
import io
import json
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {'F002': 'b28a6ff132d319cce6d70b5920ad75ae794841d7',
           'F003': '6bd5b7c23a304b513e9cff2c6706250f35081232'}


def check(ok, detail):
    if not ok:
        raise ValueError(str(detail))


def load(code):
    folder = ROOT / 'results' / code
    meta = json.loads((folder / 'manifest.json').read_bytes())
    check(meta['task'] == code and meta['base_commit'] == SOURCES[code], code)
    data = {}
    for name in ['summary.md', 'metrics.csv']:
        data[name] = (folder / name).read_bytes()
        check(meta['files'][name] == dict(bytes=len(data[name]),
              sha256=hashlib.sha256(data[name]).hexdigest()), (code, name))
    table = {}
    missing = 0
    for row in csv.DictReader(io.StringIO(data['metrics.csv'].decode('utf-8'))):
        key = tuple(row[k] for k in ['metric','model','weight_pct','cohort','age_ms','unit'])
        check(key not in table, key)
        values = [row[k] for k in ['vertical','horizontal','delta_h_minus_v']]
        if row['quality'] == 'unavailable':
            check(not any(values), key)
            table[key] = None
            missing += 1
        else:
            v,h,d = map(D, values)
            check(h-v == d, key)
            table[key] = (v,h)
    print(code, 'total', len(table), 'paired', len(table)-missing, 'unavailable', missing)
    return table


def diff(pair):
    return pair[1]-pair[0]


def main():
    old, new = load('F002'), load('F003')
    errors = []
    for model in ['noair','air5']:
        def get(table, metric, cohort, age='', unit='pct'):
            return table[metric,model,'5',cohort,str(age),unit]

        def compare(a,b):
            for x,y in zip(a,b):
                errors.append(abs(x-y))
                check(errors[-1] <= D('0.000001'), (a,b))

        for cohort,t in [('first_all',30),('first_all',40),('early_all',50),('clock80','')]:
            net = get(new,'net',cohort,t)
            compare(net,get(old,'net',cohort,t))
            if t:
                never = get(new,'never',cohort,t)
                compare(net,[100-x for x in never])
                check(get(new,'post',cohort,t,'ms') == (0,0), (cohort,t))
        net = get(new,'net','clock80')
        ever = get(new,'ever','clock80')
        back = get(new,'ever_inside','clock80')
        compare(ever,get(old,'ever','clock80'))
        compare(back,get(old,'back','clock80'))
        compare(net,[x-y for x,y in zip(ever,back)])
        share = get(new,'sleeve_in_share','first_neck',30)
        rate = get(new,'sleeve_in_out40_cond','first_neck',40)
        compare(share,get(old,'at_sleeve_or_beyond_inside','first_neck_class30',30))
        compare(rate,get(old,'net_gain_among_reached','first_neck_class30',40))
        print(model, 'H-V, percentage points unless stated')
        print('  first_all net gain 30-40',
              diff(get(new,'net','first_all',40))-diff(get(new,'net','first_all',30)))
        print('  clock80 ever, minus back, net', diff(ever),-diff(back),diff(net))
        # The share and conditional rate refer to the same subset of the neck source.
        composition = diff(share)*sum(rate)/200
        within = diff(rate)*sum(share)/200
        product = (share[1]*rate[1]-share[0]*rate[0])/100
        check(composition+within == product, model)
        total = diff(get(old,'net','first_neck',40))-diff(get(old,'net','first_neck',30))
        print('  neck-only gain / at-sleeve subset / remaining',total,product,total-product)
        print('  subset: share term / conditional term',composition,within)
        a,b,whole = [get(new,'old_near_any',c,'','ms') for c in
                     ['band_clock0_40','band_clock40_80','band_clock80']]
        check(tuple(x+y for x,y in zip(a,b)) == whole, model)
        print('  band old liquid & near particle, release/wash/whole ms',diff(a),diff(b),diff(whole))
    print('Max consistency error (points)',max(errors))
    print('No new solver data. Endpoints do not reconstruct individual events.')


if __name__ == '__main__':
    main()
