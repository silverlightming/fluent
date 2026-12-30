"""F008: paired constant-carrier screens and recheck of the archived F001 swap.
Standard library only. Units: ms, mm and mm/ms (= m/s), diameter in um.
A smooth straight annulus is only a reference. No case/trajectory files are read.
"""
import argparse
import csv
import math
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D_SET = (25, 40, 50, 75, 100, 125, 150)
OUTER, INNER, OFFSET = 7.5, 3.8, 3.30
LENGTH = 38.7644322 - 5.2
Q = 5.0 * 1e6 / 60000  # mm^3/ms
U = Q / (math.pi * (OUTER**2 - INNER**2))
RHO, SOLID = 998.2, 4430.
MU = 1.003e-3


def split(vv, vh, hv, hh):
    """First index = carrier field, second = particle effective gravity.
    Input percentages yield percentage points. Interaction is a separate contrast.
    """
    if not all(math.isfinite(x) for x in (vv, vh, hv, hh)):
        raise ValueError("Need four finite paired values")
    pv, ph = vh-vv, hh-hv
    return dict(on_v=pv, on_h=ph, particle=(pv+ph)/2,
                water=((hv-vv)+(hh-vh))/2, interaction=ph-pv, total=hh-vv)


def archive():
    with (ROOT / "results/F001/metrics.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = {(r["metric"], r["weight_pct"]):
                (float(r["vertical"]), float(r["horizontal"]))
                for r in csv.DictReader(f) if r["model"] == "rebound"
                and r["cohort"] == "first_turn" and r["age_ms"] == "40"}
    out = {}
    for metric in ("net_exit", "residence_end"):
        for weight in ("5", "10"):
            vv, hh = rows[metric, weight]
            vh, hv = rows[metric+"_swap", weight]
            ans = split(vv, vh, hv, hh)
            for term in ("water", "particle"):
                x, y = rows[metric+"_"+term, weight]
                if abs((y-x) - ans[term]) > 1e-9:
                    raise ValueError("F001 table mismatch")
            out[metric, weight] = ans
    return out


def coefficients(d_um, mu=MU, cm=.5, gravity=9.81):
    if not all(map(math.isfinite, (d_um, mu, cm, gravity))):
        raise ValueError("Nonfinite model input")
    if not 0 < d_um <= 250 or mu <= 0 or cm < 0 or gravity < 0:
        raise ValueError("Bad size or material parameter")
    d = d_um * 1e-6
    inertia = SOLID + cm*RHO
    return (1000*inertia*d*d/(18*mu), gravity*(SOLID-RHO)/inertia/1000, RHO*d/mu)


def terminal(d_um, mu=MU, cm=.5, gravity=9.81):
    tau, a, re = coefficients(d_um, mu, cm, gravity)
    lo, hi = 0., a*tau
    for _ in range(60):
        u = (lo+hi)/2
        if u*(1 + .15*(re*u)**.687) < a*tau:
            lo = u
        else:
            hi = u
    if re*hi >= 1000:
        raise ValueError("Outside drag range")
    return (lo+hi)/2


def motion(d_um, axis, *, duration=None, length=None, speed=U, slip_z=0.,
           mu=MU, cm=.5, gravity=9.81, step=.02, stokes=False):
    """Return elapsed ms, z in mm, downward transverse drift (-Y) in mm.
    Uniform liquid velocity +Z. Gravity points -Z (V) or -Y (H).
    Supply exactly one stopping condition. No collision handling.
    """
    if axis not in ("V", "H") or (duration is None) == (length is None):
        raise ValueError("Use V/H and one stopping condition")
    goal = length if duration is None else duration
    if not all(map(math.isfinite, (goal, step, speed, slip_z))) or goal <= 0 or step <= 0:
        raise ValueError("Invalid integration controls")
    tau, acc, re = coefficients(d_um, mu, cm, gravity)
    limit = acc*tau if stokes else terminal(d_um, mu, cm, gravity)
    if length is not None and speed <= max(-slip_z, limit):
        raise ValueError("Need positive axial transport throughout")
    az, ay = (-acc, 0.) if axis == "V" else (0., acc)

    def rhs(u, w):
        reynolds = re*math.hypot(u, w)
        if not stokes and reynolds >= 1000:
            raise ValueError("Outside drag range")
        k = (1 if stokes else 1 + .15*reynolds**.687) / tau
        return az-k*u, ay-k*w

    u, w = slip_z, 0.
    z = y = t = 0.
    while True:
        h = min(step, tau/(12*(1+.15*(re*max(limit, math.hypot(u,w)))**.687)))
        if duration is not None:
            h = min(h, duration-t)
        a1,b1 = rhs(u,w)
        u2,w2 = u+.5*h*a1,w+.5*h*b1
        a2,b2 = rhs(u2,w2)
        u3,w3 = u+.5*h*a2,w+.5*h*b2
        a3,b3 = rhs(u3,w3)
        u4,w4 = u+h*a3,w+h*b3
        a4,b4 = rhs(u4,w4)
        dz = h*(speed+(u+2*u2+2*u3+u4)/6)
        dy = h*(w+2*w2+2*w3+w4)/6
        if length is not None and z+dz >= length:
            fraction = (length-z)/dz
            return t+h*fraction, length, y+dy*fraction
        z, y, t = z+dz, y+dy, t+h
        if duration is not None and t >= duration:
            return t, z, y
        u += h*(a1+2*a2+2*a3+a4)/6
        w += h*(b1+2*b2+2*b3+b4)/6


@lru_cache(maxsize=24)
def _lanes(d_um, n):
    """Vertical free intervals in each cross-section strip, measured in mm."""
    if n < 4 or not 0 < d_um < 1000*(OUTER-INNER-OFFSET):
        raise ValueError("Require an open annulus for particle centers")
    a = OUTER - d_um/2000
    b = INNER + d_um/2000
    xs = (-a, OFFSET-b, OFFSET+b, a)
    strips = []
    for j, (left, right) in enumerate(zip(xs, xs[1:])):
        dx = (right-left)/n
        lengths = []
        for i in range(n):
            x = left+(i+.5)*dx
            outer = math.sqrt(max(0.,a*a-x*x))
            if j == 1:
                inner = math.sqrt(max(0.,b*b-(x-OFFSET)**2))
                lengths.append(outer-inner)  # two equal free intervals
            else:
                lengths.append(2*outer)
        strips.append((dx*(2 if j==1 else 1), lengths))
    return strips


def intercepted_pct(d_um, shift_mm, n=4096):
    """Area fraction whose straight -Y translation would meet a wall by the end.
    Uniform area measure on admissible start centers, not a collision probability.
    """
    if not math.isfinite(shift_mm) or shift_mm < 0:
        raise ValueError("Invalid transverse displacement")
    lanes = _lanes(d_um, n)
    area = sum(dx*math.fsum(lengths) for dx,lengths in lanes)
    hit = sum(dx*math.fsum(min(shift_mm, z) for z in lengths) for dx,lengths in lanes)
    return 100*hit/area


def transit(d_um, multiplier=1., n=4096, **kwargs):
    """Free-flight crossing, no wall impulses. Return tV, tH, tV-tH, H drift and intercepted area."""
    m = dict(speed=U*multiplier, length=LENGTH, **kwargs)
    v = motion(d_um, "V", **m)[0]
    h, _, y = motion(d_um, "H", **m)
    return v, h, v-h, y*1000, intercepted_pct(d_um, y, n)


def run(sensitivity=False):
    print("F001 archive: first turn age 40 ms. Exit in pp, residence in ms.")
    for k, ans in archive().items():
        print(k, " ".join(f"{name}={x:+.8f}" for name,x in ans.items()))
    print(f"Independent smooth-annulus screen, U={U:.6f} m/s L={LENGTH:.6f} mm")
    print("d_um vt_mm_s drift_um_at_0.55_6.3_30_40ms  V-H_ms,H_shift_um,area_pct at U and 2U")
    for d in D_SET:
        s = [1000*motion(d,"H",duration=t)[2] for t in (.55,6.3,30.,40.)]
        values = [1000*terminal(d), *s, *transit(d)[2:], *transit(d,2)[2:]]
        print(d, " ".join(f"{x:.6f}" for x in values))
    if sensitivity:
        print("d, U multiplier, break-even H slowdown in %, V-H ms for 0.5/1% lower H speed")
        for d in D_SET:
            for mult in (1, 2):
                v, h = transit(d, mult)[:2]
                print(d, mult, *(f"{x:.6f}" for x in (100*(1-h/v), v-h/.995, v-h/.99)))
        print("One-at-a-time variations: d, min/max V-H ms, min/max geometric interception %")
        for d in (25,50,75,100,150):
            cases = [{}, dict(mu=.8e-3), dict(mu=1.2e-3), dict(cm=0),
                     dict(slip_z=-.5),dict(slip_z=.5)]
            rows = [transit(d, **kw) for kw in cases]
            print(d, *(f"{func(r[j] for r in rows):.6f}" for j in (2,4) for func in (min,max)))
        errors = [abs(a-b) for d in D_SET for mult in (1,2)
                  for a,b in zip(transit(d,mult)[2:],transit(d,mult,n=8192,step=.01)[2:])]
        print("Max change on joint refinement, ms, um, pp:", *(max(errors[j::3]) for j in range(3)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensitivity", action="store_true")
    run(parser.parse_args().sensitivity)
