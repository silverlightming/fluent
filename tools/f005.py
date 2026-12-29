"""Read-only helpers for F005. Python >=3.9, no solver, external files or NumPy needed beyond f005_grid.csv.

Distances in micrometres, time in milliseconds. One Window per case, region and
time window. The caller resolves actual moving faces and trajectory weights.
No trajectory reader or assumed ideal geometry is hidden in these functions.
"""
import csv
import hashlib
import math
from bisect import bisect_right
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

GRID_SHA = "fc855752f14c86118492a2a004f8752341c11fad52ea25b5793514df7e24d20a"


@lru_cache(maxsize=1)
def _grid():
    raw = Path(__file__).with_name("f005_grid.csv").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != GRID_SHA:
        raise ValueError("Unexpected F005 field table")
    reader = csv.reader(raw.decode("ascii").splitlines())
    clear = list(map(float, next(reader)[1:]))
    rows = [list(map(float, r)) for r in reader]
    return [r[0] for r in rows], clear, [r[1:] for r in rows]


def _interval(axis, x):
    if not axis[0] <= x <= axis[-1]:
        raise ValueError("No extrapolation")
    i = min(bisect_right(axis, x) - 1, len(axis) - 2)
    return i, (x - axis[i]) / (axis[i + 1] - axis[i])


def _ratio(gap, clear):
    gaps, cs, grid = _grid()
    i, u = _interval(gaps, gap)
    j, v = _interval(cs, clear)
    a = (1 - v) * grid[i][j] + v * grid[i][j + 1]
    b = (1 - v) * grid[i + 1][j] + v * grid[i + 1][j + 1]
    return (1 - u) * a + u * b


def _nonnegative(value):
    return value is not None and math.isfinite(value) and value >= 0


def response(d_tool, *, diameter, opposed=False, gap=None, d_work=None, tolerance=None):
    """Return (eligibility, K or None) at the tool; feed center distances, not clearances.
    Only set opposed=True for an independently checked local normal, opposing
    nearly parallel faces and a clear fluid ray. Gap must be measured along that ray.
    """
    if not _nonnegative(d_tool) or not _nonnegative(diameter) or diameter == 0:
        return "invalid", None
    c = d_tool - diameter / 2
    if c <= 0:
        return "contact_or_overlap", None
    if c < 5:
        return "too_close", None
    if c > 75:
        return "far", None
    if not math.isclose(diameter, 50.0, rel_tol=0, abs_tol=1e-7):
        return "other_diameter", None
    if opposed is not True or not all(_nonnegative(x) for x in (gap, d_work, tolerance)):
        return "unverified_geometry", None
    if abs(d_tool + d_work - gap) > tolerance:
        return "normal_mismatch", None
    if d_work - 25 < 5 or gap - d_tool - 25 < 5:
        return "work_too_close", None
    if not 150 <= gap <= 300:
        return "gap_outside", None
    return "ok", _ratio(gap, c)


class Window:
    """Accumulate only selected samples; complete the coverage audit before reporting.

    Each weight = parcel release mass * observed time step / total released
    mass of the specified cohort in this case. Do not normalize by active mass.
    Missing samples with unknown weights require separate accounting upstream.
    """
    def __init__(self):
        self.total = defaultdict(float)
        self.reasons = defaultdict(float)

    def add(self, weight_ms, d_tool, *, diameter, **geometry):
        if not _nonnegative(weight_ms):
            raise ValueError("Invalid mass-time weight")
        if not weight_ms:
            return
        reason, k = response(d_tool, diameter=diameter, **geometry)
        self.reasons[reason] += weight_ms
        if reason == "invalid":
            return
        c = d_tool - diameter / 2
        self.total["observed"] += weight_ms
        if c <= 0:
            self.total["overlap"] += weight_ms
            return
        if c < 5:
            self.total["under5"] += weight_ms
        for limit in (10, 25, 50, 75):
            if c <= limit:
                self.total["T" + str(limit)] += weight_ms
        if 5 <= c <= 75:
            self.total["candidate"] += weight_ms
        if k is not None:
            self.total["eligible"] += weight_ms
            self.total["J"] += weight_ms * (k - 1)
            if c <= 25:
                self.total["eligible25"] += weight_ms
                self.total["J25"] += weight_ms * (k - 1)

    def values(self):
        """ms unless ratio or pct. None means unavailable, not zero."""
        t = self.total
        fields = ("observed", "overlap", "under5", "T10", "T25", "T50", "T75", "candidate")
        r = {name: t[name] if t["observed"] else None for name in fields}
        r["eligible_pct"] = 100 * t["eligible"] / t["candidate"] if t["candidate"] else None
        for suffix in ("", "25"):
            e, j = "eligible" + suffix, "J" + suffix
            r[e] = t[e] if t["observed"] else None
            r[j] = t[j] if t[e] else None
            r["mean_excess" + suffix] = t[j] / t[e] if t[e] else None
        return r


def self_test():
    from math import isclose
    common = dict(opposed=True, diameter=50, gap=200, tolerance=1.)
    for c, ref in [(5, 4.612528), (10, 2.772339), (25, 1.526137), (75, 1.066363)]:
        flag, k = response(25+c, d_work=175-c, **common)
        if flag != "ok" or abs(k-ref) > 5e-6:
            raise ValueError("Field reference mismatch")
    for dist, status in [(25, "contact_or_overlap"), (27, "too_close"), (101, "far")]:
        if response(dist, diameter=50) != (status, None):
            raise ValueError(status)
    if response(35, diameter=50)[1] is not None or response(35,d_work=130,**common)[1] is not None:
        raise ValueError("Missing or incompatible geometry was accepted")
    w = Window()
    if w.values()["T25"] is not None:
        raise ValueError("No records")
    for dist in (25, 26, 30, 35, 50, 75, 100, 101):
        w.add(.125, dist, diameter=50)
    v = w.values()
    if [v[k] for k in ("overlap","under5","T10","T25","T50","T75","J")] != [.125,.125,.375,.5,.625,.75,None]:
        raise ValueError("Bin or missing-value error")
    w = Window()
    w.add(.2, 35, d_work=165, **common)
    w.add(.1, 35, diameter=50)
    v = w.values()
    if not (isclose(v["J"], .2*(2.772339-1), abs_tol=2e-6) and isclose(v["eligible_pct"], 200/3)
            and isclose(v["J"], v["eligible"]*v["mean_excess"]) and isclose(v["T25"],.3)):
        raise ValueError("Weighted exposure mismatch")
    print("F005 helper OK: table, geometry exclusions, bins, exposure. Synthetic checks only.")


if __name__ == "__main__":
    self_test()
