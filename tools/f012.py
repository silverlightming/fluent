"""F012 offline comparison. Four independent diameters, no spectrum weights.

No arguments: check and report only the two F010 references.
SOURCE: read complete V/H pairs of d020 and/or d100 using the F011 CSV layout.
--matched: operator has independently matched settings, clocks and water fields.
No solver, no interpolation and no reconstruction of missing pairs.
"""
import argparse
import csv
import json
import tempfile
from pathlib import Path

if __package__:
    from . import f010, f010_archive, f011
else:
    import f010, f010_archive, f011

ROOT = Path(__file__).resolve().parents[1]
ORDER = (20, 50, 75, 100)
SIDES = ('V', 'H')
DT = .25
TOL_ML = 1e-6  # reproducibility of the same water history, not a CFD error bound
require = f010.require
KEYS = ('stock_ms', 't90_ms', 'auc_ms')


def pair(v, h):
    return dict(V=v, H=h, H_minus_V=None if v is None or h is None else h-v)


def summary(origin, stock, times, auc, screen, deep, old):
    delta = times['H_minus_V']
    v = stock['V']
    good = None if screen is None else (
        screen['max_change_pct'] <= 2 and screen['min_h_lower_pct'] >= 75 and
        screen['smallest_v_minus_h_ms'] > screen['drift_budget_ms'])
    return dict(origin=origin, stock_ms=stock, t90_ms=times, auc_ms=auc,
                deep15_ms=deep, old80_ms=old,
                stock_delta_pct=None if v <= f010.EPS else 100*stock['H_minus_V']/v,
                t90_delta_bounds_ms=None if delta is None else [delta-DT, delta+DT],
                continuous_checks=screen, continuous_screen_only=good,
                wash_screen_only=None if delta is None or auc['H_minus_V'] is None
                else delta+DT < 0 and auc['H_minus_V'] < 0)


def references(root=ROOT):
    m = json.loads((root/'results/F010/manifest.json').read_text(encoding='utf-8'))
    require(m['files']['metrics.csv']['sha256'] ==
            'e7589a8d64d85b1c721cbf3d57569ef014cab6e50eb8e46c2bcd5b04847d055c',
            'Unexpected F010 metrics revision')
    lookup = f010_archive._table(root, 'F010')  # checks file bytes, SHA, 5%, H-V
    out = {}
    for size in (50, 75):
        def get(metric, window, unit='ms'):
            return lookup(metric, 'run_r', f'd{size:03}_real240_{window}', unit=unit)

        turns = ('turn04', 'turn05', 'turn06')
        def average(metric):
            return pair(*(f010.mean(values) for values in zip(*(get(metric, t) for t in turns))))

        stock = average('stock_mean_ms')
        for key, reported in zip(SIDES, get('last3_mean', 'summary')):
            require(abs(stock[key]-reported) < 1e-7, 'F010 last three means disagree')
        held = get('held_from_ms', 't90')
        for a,b,c in zip(get('held_prev_ms','t90'), held, get('confirmed_ms','t90')):
            require(b-a == DT and c-b == 40, 'F010 t90 timing mismatch')
        screen = dict(max_change_pct=max(get('max_change','summary','pct')),
                      drift_budget_ms=max(sum(get('stock_drift_ms',t)) for t in turns[1:]),
                      smallest_v_minus_h_ms=min(v-h for v,h in (get('stock_mean_ms',t) for t in turns)),
                      min_h_lower_pct=min(get('strictly_lower',t,'pct')[1] for t in turns))
        out[size] = summary('F010', stock, pair(*held), pair(*get('auc_ms','wash120')),
                            screen, average('stock_deep15_ms'), average('stock_old80_ms'))
    water = {key:dict(zip(SIDES, lookup('flow_supply_ml','run_r','d050_real240_'+window,unit='ratio')))
             for key,window in (('total','all000_360'),('production','production000_240'),
                                ('wash','wash240_360'))}
    return out, water


def new_summary(data):
    def mean(name):
        return pair(*(f010.mean([row[s][name] for row in data['production'][-3:]]) for s in SIDES))
    wash = [data['wash_'+s] for s in SIDES]
    return summary('F012', mean('mean_ms'),
                   pair(*(r.get('t90',{}).get('held_from_ms') for r in wash)),
                   pair(*(r.get('auc_ms') for r in wash)), data['last_three'],
                   mean('deep15_ms'), mean('old80_ms'))


def trend(values):
    """Signed differences only. A decrease can start with H worse than V."""
    rows = {}
    for key in KEYS:
        x = [values[d][key]['H_minus_V'] for d in ORDER]
        if None in x:
            rows[key] = None
            continue
        diffs = [b-a for a,b in zip(x,x[1:])]
        rows[key] = dict(adjacent_changes_ms=diffs, end_change_ms=x[-1]-x[0],
                         all_H_lower=all(v < 0 for v in x),
                         strictly_decreasing=all(z < 0 for z in diffs))
        if key == 't90_ms':
            rows[key]['separated_decreases'] = [z < -2*DT for z in diffs]
    return rows


def compare(source=None, matched=False, root=ROOT):
    values, water = references(root)
    report = dict(by_um=values, F010_supply_ml=water, details={}, four_size_trend=None)
    if source is None:
        require(not matched, 'Supply the new ledgers before using --matched')
        return report
    traces = {}
    history_differences = []
    with tempfile.TemporaryDirectory(prefix='f012_') as folder:
        scratch = Path(folder)
        for d in (20, 100):
            label = f'd{d:03}'
            paths = [source/f'{s}_{label}.csv' for s in SIDES]
            if not any(p.exists() for p in paths):
                continue
            require(all(p.is_file() for p in paths), f'{label}: missing side')
            dv = {}
            for side,p in zip(SIDES,paths):
                # One unit per turn *for this diameter*, never sum two tracers.
                rows = f011.one(p, side, label, d*1e-6, 1., scratch)
                ml = [r['supply_ml'] for r in rows]
                traces[side,d] = ml
                prod = ml[960]
                require(0 < prod < ml[-1], f'{p.name}: missing water history')
                dv[side] = {k:y-water[k][side] for k,y in
                            (('total', ml[-1]), ('production',prod), ('wash',ml[-1]-prod))}
                history_differences.extend(abs(v) for v in dv[side].values())
            data = f010.paired(*(scratch/p.name for p in paths), stop=240, dt=DT)
            values[d] = new_summary(data)
            report['details'][d] = dict(ledger=data, supply_minus_F010_ml=dv)
    require(report['details'], 'No new V/H pair')
    if len(values) == 4:
        cross = {s:max(abs(a-b) for a,b in zip(traces[s,20],traces[s,100])) for s in SIDES}
        report['same_side_max_supply_gap_ml'] = cross
        report['same_trace'] = max(cross.values()) <= TOL_ML
    report['max_abs_supply_minus_F010_ml'] = max(history_differences)
    # Cross-run comparability needs an operator review of the actual field, not
    # a roundoff threshold on a few old, integrated flow measurements.
    report['operator_matched'] = matched
    if matched and len(values) == 4 and report['same_trace']:
        report['four_size_trend'] = trend(values)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, nargs='?')
    parser.add_argument('--matched', action='store_true', help='Physical and time-window checks passed')
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.source, args.matched), indent=2, sort_keys=True, allow_nan=False))
    except (OSError, KeyError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
