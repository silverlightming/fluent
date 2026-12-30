"""F009 offline helpers. Standard library only. No Fluent or file writes."""
import csv
import math
from pathlib import Path
from typing import NamedTuple

if __package__:
    from .f008 import split
else:
    from f008 import split

ROOT = Path(__file__).resolve().parents[1]


def first_hit(hit_ms, uncertain_ms, tau_ms):
    """First-event indicator through tau. None means unknown after a suspect frame.

    None for hit_ms denotes no observed event. For uncertain_ms it means complete
    trustworthy observation through tau or a verified absorbing state. Use the
    first missing/suspect time otherwise. A tie is unresolved. Not for net exit.
    """
    for x in (tau_ms, hit_ms, uncertain_ms):
        if x is not None and (not math.isfinite(x) or x < 0):
            raise ValueError("Invalid age")
    if tau_ms is None:
        raise ValueError("Missing horizon")
    hit = hit_ms is not None and hit_ms <= tau_ms
    if uncertain_ms is not None and uncertain_ms <= tau_ms:
        return 1 if hit and hit_ms < uncertain_ms else None
    return int(hit)


class Bounds(NamedTuple):
    # (left %, right %) for the smallest and largest right-minus-left contrasts.
    lower_pair: tuple
    upper_pair: tuple
    unresolved_pct: tuple

    @property
    def interval_pp(self):
        return tuple(h-v for v, h in (self.lower_pair, self.upper_pair))


def event_bounds(pairs, *, expected_count, expected_mass):
    """Rows (unique common key, original mass, left flag, right flag).
    Each flag is 0, 1 or None. Include zero-weight keys and all missing outcomes.
    Count and total must come from the independent source ledger for this cohort.
    """
    if not math.isfinite(expected_mass) or expected_mass <= 0:
        raise ValueError("Need a positive source mass")
    seen, weights = set(), []
    certain = [[], []]
    unknown = [[], []]
    for key, w, v, h in pairs:
        if key in seen or key is None:
            raise ValueError("Missing or duplicate pair key")
        if not math.isfinite(w) or w < 0:
            raise ValueError("Invalid mass")
        seen.add(key)
        weights.append(w)
        for i, x in enumerate((v, h)):
            if x is None:
                unknown[i].append(w)
            elif x == 1:
                certain[i].append(w)
            elif x != 0:
                raise ValueError("Use 0, 1 or None")
    total = math.fsum(weights)
    if len(seen) != expected_count or not math.isclose(total, expected_mass, rel_tol=1e-9):
        raise ValueError("Pair count or original mass does not close")
    def pct(a):
        return 100 * (math.fsum(a) / total)
    v, h = map(pct, certain)
    uv, uh = map(pct, unknown)
    return Bounds((min(100., v+uv), h), (v, min(100., h+uh)), (uv, uh))


def size_effect(d50, d75):
    """Each input is VV,VH,HV,HH, on the SAME grid, source weights and horizon.
    Feed rates as 0..100 for pp, times as ms. Do not pass archive + new run.
    """
    x, y = split(*d50), split(*d75)
    return {k: y[k]-x[k] for k in x}


def reference():
    """Check the F008 archive only. No geometric classification or run approval."""
    tab = {}
    with (ROOT/"results/F008/metrics.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if (r["weight_pct"] != "5" or r["quality"] == "unavailable" or
                    r["model"] not in ("fixed_v", "fixed_h", "actual") or
                    r["cohort"] not in ("first_all", "first_neck") or not r["age_ms"]):
                continue
            key = (r["cohort"], r["metric"], float(r["age_ms"]), r["model"])
            if key in tab:
                raise ValueError("Duplicate archive row")
            v, h, d = (float(r[k]) for k in ("vertical", "horizontal", "delta_h_minus_v"))
            if not abs((h-v)-d) <= 1e-7:
                raise ValueError("Archive delta mismatch")
            tab[key] = v, h
    def four(c, name, age):
        return tab[c, name, age, "fixed_v"] + tab[c, name, age, "fixed_h"]
    out = {}
    for c in ("first_all", "first_neck"):
        if any(four(c, "returned", 40)):
            raise ValueError("Unexpected returns in the archive")
        for name in ("sleeve", "first_exit"):
            series = []
            for i in range(41):
                age = 30+i/4
                cells = four(c, name, age)
                if (cells[0], cells[3]) != tab[c, name, age, "actual"]:
                    raise ValueError("Paired archive mismatch")
                if series and any(a>b for a,b in zip(series[-1], cells)):
                    raise ValueError("Decreasing cumulative fraction")
                series.append(cells)
            out[c, name] = series
    return out


if __name__ == "__main__":
    print("F008 only. Order VV VH HV HH. Rates in %, contrasts in pp.")
    for (cohort, metric), series in reference().items():
        for age, row in ((30, series[0]), (40, series[-1])):
            x = split(*row)
            print(cohort, metric, age, *(f"{a:.7f}" for a in row),
                  *(f"{k}={x[k]:+.7f}" for k in ("on_v", "on_h", "total")))
        delta = [row[3]-row[0] for row in series]
        mean = math.fsum((a+b)/2 for a,b in zip(delta, delta[1:]))/(len(delta)-1)
        print(f"HH-VV > 0 at {sum(d>0 for d in delta)}/41 ages, 30-40 ms mean {mean:+.7f} pp")
