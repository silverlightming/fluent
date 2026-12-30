"""F006 local field estimates from verified F005 samples, lengths in micrometres.

Pass floats in tool coordinates. No solver is launched and no files are modified.
Use one PatchWindow per geometry, case, region, cohort, sensitivity and stratum.
Only the off-axis calculation uses NumPy. No global coverage is reconstructed.
"""
import csv
import math
from functools import lru_cache
from pathlib import Path

if __package__:
    from . import f005
else:
    import f005

LEVELS = (1.5, 2.0, 2.5)
RADII = (0, 10, 25, 50)


def disk_fraction(r, k, level):
    """Integral of 1[K >= level] over a disk, piecewise linear in squared radius."""
    if len(r) != len(k) or len(r) < 2 or r[0] != 0 or not math.isfinite(level):
        raise ValueError("Invalid profile")
    total = 0.
    for i in range(1, len(r)):
        u, v = float(r[i-1]), float(r[i])
        a, b = float(k[i-1]), float(k[i])
        if not (u < v and all(map(math.isfinite, (v, a, b)))):
            raise ValueError("Bad annulus")
        if min(a, b) >= level:
            frac = 1.
        elif max(a, b) <= level:
            frac = 0.
        else:
            frac = (max(a, b) - level) / abs(b - a)
        total += (v*v - u*u) * frac
    return total / float(r[-1])**2


@lru_cache(maxsize=4096)
def local_disk(gap, clearance, order=24, images=50, intervals=200):
    """After geometry checks only. Return (K at 0/10/25/50, fractions >= 1.5/2/2.5).
    No quantization of the inputs. The cache holds small tuples, never trajectories.
    """
    if not (150 <= gap <= 300 and 5 <= clearance <= 75 and intervals >= 10
            and intervals % 10 == 0 and order >= 1 and images >= 1):
        raise ValueError("Outside F005 grid or invalid quadrature")
    import numpy as np
    if __package__:
        from .build_f005_grid import basis, nodes
    else:
        from build_f005_grid import basis, nodes
    # Neutral floating sphere between plates at potentials 0 and 1, in gap units.
    a, c = 25. / gap, (clearance + 25.) / gap
    u = nodes(order)
    z = c + a*u
    b = basis(a*np.sqrt(1-u*u), z, a, c, order, images)
    moments = np.linalg.solve(np.column_stack((b, -np.ones(len(z)))), -z)[:-1]
    r = np.linspace(0., 50., intervals + 1)
    deriv = basis(r/gap, np.zeros_like(r), a, c, order, images, True)
    k = abs(1. + deriv @ moments)
    profile = tuple(float(k[intervals*x//50]) for x in RADII)
    areas = tuple(disk_fraction(r, k, t) for t in LEVELS)
    return profile, areas


class PatchWindow:
    """Accumulate conditional patch statistics. Run f005.Window in parallel for T25/J.
    Pass the same checked geometry and w=m*dt_ms/M to both. patch_ok requires a
    verified, smooth, opposed fluid disk of radius 50 um in the same target region.
    """
    def __init__(self):
        self.e = self.ep = self.max_axis_error = 0.
        self.profiles = [0.] * len(RADII)
        self.area_time = [0.] * len(LEVELS)
        self.high_time = [0.] * len(LEVELS)

    def add(self, weight_ms, d_tool, *, patch_ok, **geometry):
        if not math.isfinite(weight_ms) or weight_ms < 0:
            raise ValueError("Bad mass-time")
        if not weight_ms:
            return "zero_weight"
        reason, k = f005.response(d_tool, **geometry)
        if k is None:
            return reason
        if patch_ok is not True:
            self.e += weight_ms
            return "patch_excluded"
        profile, fractions = local_disk(float(geometry["gap"]), float(d_tool)-25.)
        err = abs(profile[0] / k - 1.)
        if not math.isfinite(err) or err > .001:
            raise ValueError("Center differs from F005 by >0.1%, check geometry/table")
        self.max_axis_error = max(self.max_axis_error, err)
        self.e += weight_ms
        self.ep += weight_ms
        for j, value in enumerate(profile):
            self.profiles[j] += weight_ms * value
        for j, t in enumerate(LEVELS):
            self.area_time[j] += weight_ms * fractions[j]
            if profile[0] >= t:
                self.high_time[j] += weight_ms
        return "ok"

    def values(self):
        # If there are no observations, caller must mark even the time missing.
        out = dict(eligible=self.e, patch_e=self.ep,
                   patch_support=100*self.ep/self.e if self.e else None,
                   axis_error_max=self.max_axis_error if self.ep else None)
        for x, total in zip(RADII, self.profiles):
            out["k_r%d" % x] = total / self.ep if self.ep else None
        for j, t in enumerate(LEVELS):
            suffix = str(int(t*10))
            area, high = self.area_time[j], self.high_time[j]
            out["area_time"+suffix] = area if self.ep else None
            out["area_pct"+suffix] = 100*area/self.ep if self.ep else None
            out["center_pct"+suffix] = 100*high/self.ep if self.ep else None
        return out


def recheck_ball():
    """Split the archived ball J difference into duration and conditional mean terms."""
    path = Path(__file__).resolve().parents[1] / "results/F005/metrics.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        source = {(r["model"], r["metric"]): (float(r["vertical"]), float(r["horizontal"]))
                  for r in csv.DictReader(handle) if r["cohort"] == "ball_release"
                  and r["metric"] in ("eligible", "field_j", "candidate", "field_coverage")}
    for model in ("noair", "air5"):
        ev, eh = source[model, "eligible"]
        jv, jh = source[model, "field_j"]
        cv, ch = source[model, "candidate"]
        pv, ph = source[model, "field_coverage"]
        if max(abs(pv-100*ev/cv), abs(ph-100*eh/ch)) > 1e-6:
            raise ValueError("Archived coverage mismatch")
        rv, rh = jv/ev, jh/eh
        duration = (eh-ev)*(rh+rv)/2
        intensity = (eh+ev)*(rh-rv)/2
        if abs(duration+intensity-(jh-jv)) > 1e-12:
            raise ValueError("Archived decomposition mismatch")
        print("%s F005 ball: dJ=%+.10f ms, E term=%+.10f, J/E term=%+.10f, "
              "coverage change=%+.5f pp" % (model, jh-jv, duration, intensity, ph-pv))


def self_test():
    def require(ok, label):
        if not ok:
            raise ValueError(label)
    # A disk, an outer ring, a flat profile right at threshold, two crossings.
    for k, expected in [([3, 1], .5), ([1, 3], .5), ([2, 2], 1.), ([1, 1], 0.)]:
        require(disk_fraction([0, 2], k, 2) == expected, "Analytic area")
    require(disk_fraction([0, 1, 2], [1, 3, 1], 2) == .5, "Annuli")
    w = PatchWindow()
    require(w.values()["area_pct20"] is None, "Empty mask")
    params = dict(diameter=50., gap=200., tolerance=1., opposed=True)
    require(w.add(.1, 35., patch_ok=True, diameter=50.) == "unverified_geometry", "Mask")
    require(w.add(.1, 35., patch_ok=True, d_work=130., **params) == "normal_mismatch", "Gap")
    require(w.add(.5, 35., patch_ok=False, d_work=165., **params) == "patch_excluded", "Edge")
    require(w.values()["area_time20"] is None, "Missing area")
    w.add(.2, 35., patch_ok=True, d_work=165., **params)
    w.add(.3, 100., patch_ok=True, d_work=100., **params)
    v = w.values()
    require(v["patch_support"] == 50. and v["center_pct20"] == 40., "Weights")
    require(0 < v["area_pct25"] < v["area_pct20"] < v["area_pct15"] < 40, "Thresholds")
    require(math.isclose(v["area_time20"]*100, v["area_pct20"]*v["patch_e"]), "Units")
    peak = 0.
    for gap, clear in [(150,5), (200,10), (237.5,13.25), (250,25), (300,75)]:
        profile, fr = local_disk(gap, clear)
        refined, f2 = local_disk(gap, clear, 36, 80, 400)
        peak = max(peak, max(abs(a-b) for a,b in zip(fr, f2)))
        require(abs(profile[0]/refined[0]-1) < 1.e-4, "Axis convergence")
    require(peak < .0001, "Area convergence")
    print("F006 synthetic disk tests OK. Max fraction change %.3g on five checks." % peak)


def convergence():
    """Optional deterministic refinement check on 55 fixed and 45 random input pairs."""
    import random
    rng = random.Random(610)
    samples = [(h,c) for c in (5,6.125,10,12.25,15,16.75,18,20.5,25.5,50.5,75)
               for h in (150,202.5,230,262.5,300)]
    samples += [(rng.uniform(150,300), rng.uniform(5,75)) for _ in range(45)]
    axis = radial = area = 0.
    for h,c in samples:
        p,f = local_disk(h,c)
        q,g = local_disk(h,c,36,80,400)
        _,k = f005.response(25+c, diameter=50, opposed=True, gap=h,
                            d_work=h-25-c, tolerance=1.)
        axis = max(axis, abs(p[0]/k - 1.))
        radial = max(radial, max(abs(x/y-1.) for x,y in zip(p,q)))
        area = max(area, max(abs(x-y) for x,y in zip(f,g)))
        if not (1 >= f[0] >= f[1] >= f[2] >= 0):
            raise ValueError("Area order")
    print("100 checks: axis vs table relative %.4g, profile relative %.4g, "
          "area absolute %.6g pp" % (axis, radial, area*100))
    if axis > .001 or radial > .0001 or area > .0001:
        raise ValueError("Inspect convergence before using patch estimates")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refine", action="store_true", help="also run 100 convergence checks")
    args = parser.parse_args()
    recheck_ball()
    try:
        self_test()
        if args.refine:
            convergence()
    except ModuleNotFoundError as exc:
        if exc.name != "numpy":
            raise
        print("NumPy unavailable. Skip patch estimates, continue geometry and F005 metrics.")
