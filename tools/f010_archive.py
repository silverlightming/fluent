"""Offline F010 references from published tables. No trajectory reads or solver calls.

All pairs are (vertical, horizontal right) at 5% upper-source mass weight.
F001 uses continuous injection. F002/F003/F005 share one stop at 40 ms.
F009 reports equal particle ages, never a stop or a mixed-age clock.
"""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _check(a, b, label):
    if not math.isclose(a, b, rel_tol=0, abs_tol=1e-6):
        raise ValueError(f"{label} mismatch: {a} vs {b}")


def _table(root, task):
    folder = Path(root) / "results" / task
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    raw = (folder / "metrics.csv").read_bytes()
    if (manifest["task"] != task or manifest["files"]["metrics.csv"] !=
            {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}):
        raise ValueError(f"{task} metrics manifest mismatch")
    rows = {}
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        if r["weight_pct"] != "5" or r["quality"] == "unavailable":
            continue
        key = r["metric"], r["model"], r["cohort"], r["age_ms"], r["unit"]
        if key in rows:
            raise ValueError(f"{task} duplicate {key}")
        v, h, delta = (float(r[k]) for k in ("vertical", "horizontal", "delta_h_minus_v"))
        _check(h-v, delta, (task, key))
        rows[key] = v, h

    def pair(metric, model, cohort, age="", unit="pct"):
        return rows[metric, model, cohort, str(age), unit]
    return pair


def archive(root=ROOT):
    """Return named pairs. A bound row uses opposite extrema for the H-V contrast."""
    f1, f2, f3, f5, f9 = (_table(root, f"F{i:03}") for i in (1, 2, 3, 5, 9))
    out = {}
    for model in ("rebound", "reversible"):
        # One turn produces 100 units. Never subtract two cumulative percentages.
        key = f"F001 {model} "
        one = tuple(100-x for x in f1("net_exit", model, "clock_40"))
        both = tuple(2*(100-x) for x in f1("net_exit", model, "clock_80"))
        out[key+"add1_units"] = one
        out[key+"add2_units"] = tuple(y-x for x, y in zip(one, both))
        out[key+"stock80_units"] = both
        out[key+"stock80_pct_of_released"] = tuple(x/2 for x in both)
        out[key+"stock80_over_q_ms"] = tuple(x*40/100 for x in both)

    for model in ("noair", "air5"):
        key = f"F002 {model} "
        start = tuple(100-x for x in f2("net", model, "clock40"))
        if min(start) <= 0:
            raise ValueError("Empty cavity at cutoff")
        out[key+"stop_pct_of_released"] = start

        def norm(pair):
            return tuple(100*(x/s) for x, s in zip(pair, start))

        for lag in ((0, 40) if model == "noair" else (0, 20, 40, 60, 80)):
            tag = model if lag <= 40 else "air5_extend"
            now = f2("net", tag, f"clock{40+lag}")
            out[key+f"remaining{lag}_pct_of_stop"] = norm(100-x for x in now)

        # F003 reports no observed return before the cutoff (earliest age 55.14 ms).
        # At +40 ms, back_now may include particles already outside at the cutoff.
        net, ever, back = (f3(k, model, "clock80") for k in ("net", "ever", "ever_inside"))
        for k, values in (("net", net), ("ever", ever), ("back", back)):
            for x, y in zip(f2(k, model, "clock80"), values):
                _check(x, y, k)
        for n, e, b in zip(net, ever, back):
            _check(e-b, n, "net outside")
        never = norm(100-x for x in ever)
        inside_again = norm(back)
        out[key+"never40_pct_of_stop"] = never
        out[key+"back_inside40_pct_of_stop"] = inside_again
        # Of those INSIDE at cutoff, at most the newly exited can still be outside.
        hi = tuple(100-x for x in never)
        lo = tuple(max(0., x-y) for x, y in zip(hi, inside_again))
        out[key+"stop_cohort_first_exit40_pct"] = hi
        out[key+"stop_cohort_out40_lo_pct"] = hi[0], lo[1]
        out[key+"stop_cohort_out40_hi_pct"] = lo[0], hi[1]

        for phase, target in (("release", 20.125), ("wash", 40.)):
            parts = [f5("ledger_"+k, model, "tool_"+phase, unit="ms")
                     for k in ("inside", "returnspace", "escaped", "lost", "total")]
            for inside, ext, esc, lost, total in zip(*parts):
                _check(total, target, phase)
                _check(inside+ext+esc, total, phase)
                _check(lost, 0., "lost mass")
            out[f"F005 {model} {phase}_area_per_released_ms"] = parts[0]
            if phase == "wash":
                out[f"F005 {model} wash_area_per_stop_ms"] = norm(parts[0])

    for diameter in (50, 75):
        key = f"F009 d{diameter} "
        for src, metric, age in (("neck", "sleeve", 30), ("neck", "first_exit", 40),
                                 ("all", "net", 40), ("all", "window", 40),
                                 ("all", "external", 40), ("all", "escaped", 40)):
            cohort = f"first_{src}_d{diameter:03}_event"
            vv, vh = f9(metric, "run_v", cohort, age)
            hv, hh = f9(metric, "run_h", cohort, age)
            for a, b in zip((vv, hh), f9(metric, "run_actual", cohort, age)):
                _check(a, b, metric)
            name = key+src+"_"+metric+("_30to40" if metric == "window" else str(age))
            out[name+"_actual_pct"] = vv, hh
            out[name+"_direction_pct"] = (vv+hv)/2, (vh+hh)/2
        for net, ext, esc in zip(*(out[key+"all_"+k+"40_actual_pct"]
                                    for k in ("net", "external", "escaped"))):
            _check(net, ext+esc, "F009 destination")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    print("Archive only. No new F010 results. Right-left differences in pp for percentages.")
    print("Direction rows average across fields. Bound rows use opposite V and H extrema.")
    print("F001: 100 units/turn. F002: ms after stop. F009: particle age in ms.")
    print("{:48} {:>12} {:>12} {:>12}".format("Reference", "Left (V)", "Right (H)", "Right-Left"))
    for name, (v, h) in archive(args.root).items():
        print(f"{name:48} {v:12.6f} {h:12.6f} {h-v:+12.6f}")
