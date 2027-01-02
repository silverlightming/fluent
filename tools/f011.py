"""F011 offline checks for the fixed 240+120 ms paired seven-bin experiment.

plan: a full-source ledger template, not a Fluent injection file or a result.
mix INPUT OUTPUT: read 14 weighted ledgers and write into a NEW directory.
Mass unit in the inputs is the entire seven-bin mass emitted per revolution.
Supply is one cumulative net-water trace per orientation, repeated across bins.
No Fluent calls. No reconstruction of missing tracks. Python 3.9 or later.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import sys
import tempfile

if __package__:
    from . import f010, TC4_Li2017_weights as li
else:
    import f010
    import TC4_Li2017_weights as li

STOP, LAST, DT = 240, 360, 0.25
BATCHES = int(STOP / DT)
COUNT = int(LAST / DT) + 1
MASS = ('issued', 'inside', 'outer', 'escaped', 'old80', 'deep15')
LEDGER = ('time_ms',) + MASS + ('supply_ml',)
FIELDS = ('side', 'bin_id', 'diameter_m') + LEDGER
GROUPS = (('b04', 'b03'), ('b05', 'b06'), ('b02', 'b07'), ('b01',))
TABLE = Path(__file__).with_name('TC4_Li2017_EDM_7bins.txt')
require = f010.require


def plan():
    rows = li.bins()
    li.verify(rows)
    require(TABLE.read_text(encoding='utf-8') == li.make_txt(rows),
            'The reference table and integrated distribution differ')
    return {f'b{i:02}': (d / 1e6, w)
            for i, (_, _, d, _, w) in enumerate(rows, 1)}


def show_plan():
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(('bin_id','diameter_m','mass_fraction','per_batch_full_turn_units',
                     'total_full_turn_units','release_packages_per_side','fallback_group'))
    for name, (diam, w) in plan().items():
        order = next(i for i, g in enumerate(GROUPS, 1) if name in g)
        writer.writerow((name, f'{diam:.14e}', f'{w:.14f}', f'{w/160:.15g}',
                         f'{6*w:.15g}', BATCHES*124, order))


def write_ledger(path, rows):
    with path.open('x', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=LEDGER)
        writer.writeheader()
        writer.writerows(rows)


def one(path, side, name, diam, w, scratch):
    """Check actual diameter, time grid and per-bin balance before combining."""
    out = []
    with path.open(encoding='utf-8-sig', newline='') as f:
        data = csv.DictReader(f, strict=True)
        require(tuple(data.fieldnames or []) == FIELDS, f'{path.name}: wrong columns')
        for r in data:
            where = f'{path.name} line {data.line_num}'
            require(None not in r and all(r.values()), f'{where}: wrong cell count')
            require((r['side'], r['bin_id']) == (side, name), f'{where}: wrong case')
            require(math.isclose(float(r['diameter_m']), diam, rel_tol=1e-6),
                    f'{where}: wrong diameter or units')
            y = {k: float(r[k]) for k in LEDGER}
            require(all(math.isfinite(v) and v >= 0 for v in y.values()),
                    f'{where}: non-finite or negative ledger entry')
            out.append(y)
            require(len(out) <= COUNT, f'{where}: outside the primary window')
    require(len(out) == COUNT, f'{path.name}: incomplete 240+120 ms history')
    normalized = scratch / path.name
    write_ledger(normalized, ({k: v/w if k in MASS else v for k,v in row.items()}
                               for row in out))
    f010.read(normalized, STOP, DT)
    return out


def side_mix(src, side, weights, scratch):
    ledgers = [one(src / f'{side}_{name}.csv', side, name, d, w, scratch)
               for name, (d,w) in weights.items()]
    result = []
    for records in zip(*ledgers):
        t, ml = records[0]['time_ms'], records[0]['supply_ml']
        require(all(abs(r['supply_ml']-ml) <= 1e-6 for r in records),
                f'{side} at {t} ms: net supply traces differ across bins')
        result.append(dict(time_ms=t, supply_ml=ml,
                           **{k:math.fsum(r[k] for r in records) for k in MASS}))
    require(result[int(STOP/DT)]['supply_ml'] > 0 and
            result[-1]['supply_ml'] > result[int(STOP/DT)]['supply_ml'],
            f'{side}: missing production or wash supply')
    return result


def mix(src, dest):
    weights = plan()
    require(not dest.exists(), 'Use a new output directory')
    with tempfile.TemporaryDirectory(prefix='f011_') as temp:
        scratch = Path(temp)
        ledgers = {s:side_mix(src, s, weights, scratch) for s in ('V','H')}
        for s, rows in ledgers.items():
            write_ledger(scratch / (s+'.csv'), rows)
        a = f010.paired(scratch/'V.csv', scratch/'H.csv', STOP, DT)
        tail = a['production'][-3:]
        check = a['last_three']
        report = {'mix':a, 'per_bin':{}, 'H_minus_V_ms':{}, 'screen_only':{}}
        diff = report['H_minus_V_ms']
        diff['mean_last3'] = f010.mean([t['delta_mean_ms'] for t in tail])
        screen = report['screen_only']
        screen['drift_limits_pct'] = {str(k):check['max_change_pct'] <= k for k in (1,2,3)}
        screen['lower_time_minima_pct'] = {str(k):check['min_h_lower_pct'] >= k for k in (50,75,90)}
        screen['beats_drift'] = check['smallest_v_minus_h_ms'] > check['drift_budget_ms']
        v,h = a['wash_V'],a['wash_H']
        if 'auc_ms' in v and 'auc_ms' in h:
            diff['auc'] = h['auc_ms']-v['auc_ms']
            for key in ('t50','t90'):
                tv,th = (z[key]['held_from_ms'] for z in (v,h))
                diff[key] = None if tv is None or th is None else th-tv
                if diff[key] is not None:
                    diff[key+'_sampling_interval'] = [diff[key]-DT, diff[key]+DT]
        # Diagnostic contributions to the continuous-period difference are additive.
        # Concentration ratios, clearance times and normalized wash areas are not.
        for name, (_,w) in weights.items():
            r = f010.paired(scratch/f'V_{name}.csv', scratch/f'H_{name}.csv', STOP, DT)
            r['mass_fraction'] = w
            r['weighted_last3_diff_ms'] = w*f010.mean(
                [t['delta_mean_ms'] for t in r['production'][-3:]])
            report['per_bin'][name] = r
        total = math.fsum(r['weighted_last3_diff_ms'] for r in report['per_bin'].values())
        require(abs(total-diff['mean_last3']) < 1e-8, 'Contributions fail to close')
        payload = json.dumps(report, indent=2, allow_nan=False)+'\n'
    dest.mkdir()
    for s, rows in ledgers.items():
        write_ledger(dest / (s+'_mix.csv'), rows)
    (dest/'checks.json').write_text(payload, encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('plan')
    run = sub.add_parser('mix')
    run.add_argument('source', type=Path)
    run.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'plan':
            show_plan()
        else:
            result = mix(args.source, args.output)
            print(json.dumps(result['H_minus_V_ms'], allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
