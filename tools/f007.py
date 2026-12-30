"""F007 offline helpers. Standard library, no solver. Run from repo for archive checks.
The caller resolves field units, moving-grid transforms, masks and sampling coverage.
Times in ms, absolute liquid speeds in m/s, mass units consistent within a comparison.
"""
import csv
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[1]
U_REF = 2 * math.pi * .0038 * 1500 / 60


def nn(*xs):
    if not all(math.isfinite(x) and x >= 0 for x in xs):
        raise ValueError("Expected finite nonnegative quantities")


def ratio(x, y):
    return x / y if y else None


@dataclass(frozen=True)
class Step:
    """One measured time interval. Feed is integrated incoming supply, not a rate."""
    t0: float
    t1: float
    feed: float
    liquid: float
    fresh: float


def _series(steps, start, end):
    seq = tuple(steps)
    last = start
    for s in seq:
        nn(s.t0, s.t1, s.feed, s.liquid, s.fresh)
        if s.t1 <= s.t0 or s.liquid <= 0 or s.fresh > s.liquid:
            raise ValueError("Missing liquid or invalid step")
        if abs(s.t0-last) > 1e-8:
            raise ValueError("Gap or overlap in time")
        last = s.t1
    if not seq or abs(last-end) > 1e-8:
        raise ValueError("Incomplete window")
    return seq


def renewal(vertical, horizontal, end_ms=80.):
    """Full prefixes starting at tracer switch. Old-fraction integrals at shared time
    and shared dose. Use step-end C for each interval and truncate the last dose bin.
    Stop upstream for missing samples. Returns one dictionary per posture (V,H).
    """
    nn(end_ms)
    both = [_series(s, 0., end_ms) for s in (vertical, horizontal)]
    if len(both[0]) != len(both[1]) or any(abs(a.t1-b.t1)>1e-8 for a,b in zip(*both)):
        raise ValueError("Use matched physical steps")
    amounts = [math.fsum(s.feed for s in seq) for seq in both]
    cap = min(amounts)
    if not cap:
        raise ValueError("No common positive dose")
    denom = math.fsum((s.t1-s.t0)*s.liquid for s in both[0])

    def run(seq, feed):
        old_ms = old_dose = fresh_t = total_t = q = 0.
        for s in seq:
            old = 1. - s.fresh/s.liquid
            dt = s.t1-s.t0
            old_ms += dt*old
            old_dose += min(s.feed, max(0., cap-q))*old
            fresh_t += dt*s.fresh
            total_t += dt*s.liquid
            q += s.feed
        return dict(old_ms=old_ms, old_time_pct=100*old_ms/end_ms,
                    old_dose_pct=100*old_dose/cap, dose_kept_pct=100*cap/feed,
                    end_fresh_pct=100*seq[-1].fresh/seq[-1].liquid,
                    feed_ratio=feed/amounts[0], liquid_ratio=total_t/denom,
                    fresh_ratio=fresh_t/denom, old_ratio=(total_t-fresh_t)/denom)
    return tuple(run(s, q) for s,q in zip(both,amounts))


def balance(start, end, inward, outward, source=0.):
    """Whole fixed control volume. Positive directional totals. Source signed.
    Use the same conserved quantity throughout. Ratios are fractions, not percents.
    """
    nn(start, end, inward, outward)
    if not math.isfinite(source):
        raise ValueError("Nonfinite source")
    residual = inward-outward+source-(end-start)
    return dict(residual=residual, residual_ratio=ratio(residual,inward),
                out_in=ratio(outward,inward), storage_ratio=ratio(end-start,inward))


def snapshot(cells, high=.10, slow=.1*U_REF, old_cut=.5):
    """One synchronous frame in one geometric mask. Each unique row contains
    (intersected volume, liquid mass inside it, air volume fraction, liquid tracer C,
    absolute liquid speed). Use None for an unavailable field. Do not supply mixture
    speed or infer air by subtracting liquid from 1. Incomplete fields stay missing.
    """
    nn(high,slow,old_cut)
    if high>1 or old_cut>1:
        raise ValueError("Invalid thresholds")
    vol=mass=air_vol=rich=low=old=joint=triple=fresh=0.
    air_ok=vel_ok=c_ok=True
    for v,m,air,c,u in cells:
        nn(v,m)
        if v==0:
            if m: raise ValueError("Mass outside mask")
            continue
        vol += v
        mass += m
        if air is None:
            air_ok=False
        else:
            if not 0<=air<=1: raise ValueError("Invalid air fraction")
            air_vol += v*air
            if air>=high: rich += v
        if not m: continue
        if c is None:
            c_ok=False
        else:
            if not 0<=c<=1: raise ValueError("Invalid tracer")
            fresh += c*m
            if c<old_cut: old += m
        if u is None:
            vel_ok=False
        else:
            nn(u)
            if u<slow:
                low += m
                if c is not None and c<old_cut:
                    joint += m
                    if air is not None and air>=high: triple += m
    if not vol: raise ValueError("Empty geometric mask")
    return dict(liquid=mass, fresh=fresh if c_ok else None,
                air_pct=100*air_vol/vol if air_ok else None,
                rich_pct=100*rich/vol if air_ok else None,
                slow_pct=ratio(100*low,mass) if vel_ok else None,
                old_zone_pct=ratio(100*old,mass) if c_ok else None,
                old_slow_pct=ratio(100*joint,mass) if vel_ok and c_ok else None,
                rich_old_slow_pct=ratio(100*triple,mass) if vel_ok and c_ok and air_ok else None)


def anchor_trial(t50, t90, final, bend=0.):
    """Identifiability check, never a substitute for measured histories.
    Synthetic piecewise curves between (0,0), (t50,.5), (t90,.9), (80,final).
    Within each interval replace x by x + 4*bend*x*(1-x), 0<=x<=1.
    Integrate 1-C analytically. This family deliberately omits observed recrossings.
    """
    if not (0 < t50 < t90 < 80 and .9 <= final <= 1 and abs(bend) <= .25):
        raise ValueError("Invalid anchor test")
    points = [(0., 0.), (t50, .5), (t90, .9), (80., final)]
    return math.fsum((b-a)*(1 - (u+v)/2 - 2*bend*(v-u)/3)
                     for (a,u),(b,v) in zip(points,points[1:]))


def archive():
    """Read already-published values. No new workstation data are inferred."""
    def load(task):
        with (ROOT/'results'/task/'metrics.csv').open(encoding='utf-8-sig',newline='') as f:
            return {(r['model'],r['cohort'],r['metric']):tuple(float(r[k]) for k in ('vertical','horizontal'))
                    for r in csv.DictReader(f) if r['quality']!='unavailable' and not r['age_ms']}
    a=load('F002')
    b=load('F004')
    flow={}
    for line in (ROOT/'results/F002/summary.md').read_text(encoding='utf-8').splitlines():
        parts=[s.strip() for s in line.split('|')]
        if len(parts)>4 and parts[1] in ('AV','AH','BV','BH'):
            flow[parts[1]]=float(parts[3]),float(parts[4])
    def diff(x): return x[1]-x[0]
    print("F002/4 archive only. H-V. Times to dose use 80 ms mean flows (approximation).")
    for m,tag in [('noair','A'),('air5','B')]:
        q=[flow[tag+s][0] for s in 'VH']
        print("%s water H vs V %+.4f%%" % (tag,100*diff(q)/q[0]))
        for zone in ('band','cavity','sleeve','mouth'):
            c=a[m,'clock80_'+zone,'end_C']
            print("  %-7s C80 %+.4f pp" % (zone,100*diff(c)))
        for zone,key in [('band','t50'),('band','t90'),('cavity','t50')]:
            t=a[m,'clock80_'+zone,key]
            # 1 L/min = 1000/60 microlitres/ms
            v=[qi*ti*1000/60 for qi,ti in zip(q,t)]
            print("  %s %s: dt=%+.6f ms, estimated dV=%+.4f uL, V-equivalent dt=%+.5f ms" %
                  (zone,key,diff(t),diff(v),diff(v)*60/1000/q[0]))
        trial = []
        for sign in (-1,0,1):
            values = [anchor_trial(a[m,'clock80_band','t50'][i], a[m,'clock80_band','t90'][i],
                                   a[m,'clock80_band','end_C'][i], sign*(2*i-1)*.01)
                      for i in (0,1)]
            trial.append(diff(values))
        print("  synthetic anchors only, d old-ms (slower H, linear, faster H): "
              "%+.5f %+.5f %+.5f" % tuple(trial))
        r,w,all_=['band_'+n+'_d25' for n in ('release','wash','all')]
        def f(win): return [1-x for x in b[m,win,'old_fraction']]
        p=[x/y for x,y in zip(b[m,w,'near_valid'],b[m,all_,'near_valid'])]
        terms=[(1-fmean(p))*diff(f(r)),fmean(p)*diff(f(w)),diff(p)*(fmean(f(w))-fmean(f(r)))]
        if abs(sum(terms)-diff(f(all_)))>1e-7:
            raise ValueError("F004 time decomposition failed")
        print("  F004 particle-conditioned fresh fraction: release %+.5f pp, wash %+.5f pp;"
              " all %+.5f pp = %+.5f %+.5f %+.5f pp" %
              tuple(100*x for x in (diff(f(r)),diff(f(w)),diff(f(all_)),*terms)))
    band=a['air5','clock80_band','mean_air']
    whole=a['air5','clock80_cavity','mean_air']
    e=[x/y for x,y in zip(band,whole)]
    print("B air feed H vs V %+.4f%%, band %+.6f pp, band/cavity V %.6f H %.6f (%+.4f%%)" %
          (100*(flow['BH'][1]/flow['BV'][1]-1),diff(band),*e,100*diff(e)/e[0]))


if __name__=='__main__':
    archive()
