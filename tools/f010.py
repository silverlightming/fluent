"""F010. Read paired, uniformly sampled inventories. No Fluent calls or writes.

One CSV per side. Rows at t=0 and every step, including the stop frame.
time_ms,issued,inside,outer,escaped[,old80,deep15,supply_ml]
Mass unit = one full turn of injected mass. 'old80' and 'deep15' are subsets
of 'inside'. Optional supply_ml is cumulative NET liquid supply since t=0.
Usage: python -B tools/f010.py V.csv H.csv --stop-ms 240 --step-ms 0.25
Use --stop-ms equal to the final time for a production-only record.
"""

import argparse
import csv
import json
import math
from pathlib import Path

PERIOD = 40.0
EPS = 1e-8  # ledger consistency in units of one turn, not a solver error bound
FIELDS = ("time_ms", "issued", "inside", "outer", "escaped")
OPTIONAL = ("old80", "deep15", "supply_ml")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def steps(ms, dt):
    require(math.isfinite(dt) and dt > 0 and math.isfinite(ms) and ms >= 0,
            "Invalid time or time step")
    n = round(ms / dt)
    require(abs(n*dt - ms) <= 1e-8, "Time is not on the sampling grid")
    return n


def read(path, stop, dt):
    """Validate a complete, constant-rate, zero initial inventory run."""
    cut = steps(stop, dt)
    require(cut > 0 and stop % PERIOD == 0, "Stop at a whole production turn")
    rows = []
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        source = csv.DictReader(stream, strict=True)
        fields = source.fieldnames or []
        require(len(set(fields)) == len(fields) and set(FIELDS) <= set(fields)
                and set(fields) <= set(FIELDS+OPTIONAL), "Invalid columns")
        for i, raw in enumerate(source):
            msg = f"{Path(path).name}, line {source.line_num}"
            require(None not in raw and all(raw.values()), "Missing or extra cell at "+msg)
            row = {k: float(v) for k, v in raw.items()}
            require(all(math.isfinite(v) and v >= 0 for v in row.values()),
                    "Invalid value at "+msg)
            require(abs(row["time_ms"] - i*dt) <= 1e-8, "Missing or repeated step at "+msg)
            require(abs(row["issued"] - min(i, cut)*dt/PERIOD) <= EPS,
                    "Wrong source rate or stop at "+msg)
            total = row["inside"] + row["outer"] + row["escaped"]
            require(abs(total-row["issued"]) <= EPS, "Mass imbalance at "+msg)
            for key in ("old80", "deep15"):
                require(row.get(key, 0) <= row["inside"]+EPS, "Invalid subset at "+msg)
            require(row.get("old80", 0) <= min(cut*dt, max(0., i*dt-80+dt))/PERIOD + EPS,
                    "Old mass exceeds births through this age at "+msg)
            if rows:
                require(row["escaped"]+EPS >= rows[-1]["escaped"], "Escape count decreased at "+msg)
                if "supply_ml" in row:
                    require(row["supply_ml"] >= rows[-1]["supply_ml"], "Nonmonotone supply at "+msg)
            else:
                require(row.get("supply_ml", 0.) <= EPS, "Supply must start at zero")
            rows.append(row)
    require(len(rows) > cut, "Missing production or stop frame")
    return rows


def mean(a):
    return math.fsum(a) / len(a)


def turn(rows, k, n):
    """Right endpoint averages on ((k-1)T,kT]. Inventory divided by mass rate = ms."""
    a = (k-1)*n
    r = rows[a+1:a+n+1]
    y = [x["inside"]*PERIOD for x in r]
    out = dict(mean_ms=mean(y), peak_ms=max(y), end_ms=y[-1],
               gain_ms=y[-1]-rows[a]["inside"]*PERIOD)
    for name in ("old80", "deep15"):
        if name in r[0]:
            out[name+"_ms"] = mean([x[name]*PERIOD for x in r])
    if k > 1:
        prev = [x["inside"]*PERIOD for x in rows[a-n+1:a+1]]
        out["drift_ms"] = abs(mean(y) - mean(prev))
        out["phase_l1_ms"] = mean([abs(x-z) for x,z in zip(y,prev)])
        if mean(prev) > 0:
            out["drift_pct"] = 100*out["drift_ms"]/mean(prev)
            out["phase_l1_pct"] = 100*out["phase_l1_ms"]/mean(prev)
    return out


def threshold(r, level, dt):
    """First detection and earliest onset with a full 40 ms of confirmation.
    r includes s=0. Re-entry above the level restarts the confirmation clock.
    """
    hold = steps(PERIOD, dt)
    first = onset = None
    for j, value in enumerate(r):
        if value <= level + 1e-12:
            if first is None:
                first = j*dt
            if onset is None:
                onset = j
            if j-onset >= hold:
                return dict(first_ms=first, held_from_ms=onset*dt, confirmed_ms=j*dt)
        else:
            onset = None
    return dict(first_ms=first, held_from_ms=None, confirmed_ms=None)


def wash(rows, dt):
    """Total in-cavity balance including re-entries, not a tagged survivor curve."""
    if len(rows) <= 1:
        return None
    if rows[0]["inside"] <= EPS:
        return {"status": "empty_at_stop"}
    r = [v["inside"]/rows[0]["inside"] for v in rows]
    area = math.fsum(r[1:])*dt
    out = dict(duration_ms=dt*(len(r)-1), auc_ms=area,
               mean_remaining_pct=100*mean(r[1:]), end_remaining_pct=100*r[-1],
               t50=threshold(r, .50, dt), t90=threshold(r, .10, dt))
    for t in range(20, int(out["duration_ms"])+1, 20):
        out[f"r{t}_pct"] = 100*r[steps(t, dt)]
    if "supply_ml" in rows[0]:
        out["wash_ml"] = rows[-1]["supply_ml"]-rows[0]["supply_ml"]
    return out


def longest(flags):
    best = run = 0
    for flag in flags:
        run = run+1 if flag else 0
        best = max(best, run)
    return best


def stability(cycles, limit=2.):
    """A paired numerical screen, not a confidence interval or proof of steady state."""
    if len(cycles) < 3:
        return None
    tail = cycles[-3:]
    drifts = []
    for row in tail[1:]:
        for side in ("V", "H"):
            a = row[side]
            if a["mean_ms"] <= EPS or "drift_pct" not in a:
                return None
            drifts.extend([a["drift_pct"], a["phase_l1_pct"],
                           100*abs(a["gain_ms"])/a["mean_ms"]])
    budget = max(row["V"]["drift_ms"]+row["H"]["drift_ms"] for row in tail[1:])
    return dict(max_change_pct=max(drifts), limit_pct=limit,
                passed=max(drifts) <= limit, drift_budget_ms=budget,
                smallest_v_minus_h_ms=min(-row["delta_mean_ms"] for row in tail),
                min_h_lower_pct=min(row["h_lower_pct"] for row in tail))


def volume_points(rows):
    """First observed frame reaching each 40 ms equivalent of 5 L/min. No interpolation."""
    if not rows or "supply_ml" not in rows[0] or rows[0]["inside"] <= EPS:
        return []
    points = []
    for row in rows:
        ml = row["supply_ml"]-rows[0]["supply_ml"]
        if ml >= (len(points)+1)*5*PERIOD/60 - 1e-10:
            require(ml < (len(points)+2)*5*PERIOD/60 - 1e-10, "Check supply units or gaps")
            points.append(dict(target_ml=(len(points)+1)*5*PERIOD/60, actual_ml=ml,
                               lag_ms=row["time_ms"]-rows[0]["time_ms"],
                               remaining_pct=100*row["inside"]/rows[0]["inside"]))
    return points


def paired(v_path, h_path, stop=240., dt=.25):
    n = steps(PERIOD, dt)
    require(n >= 2 and n % 2 == 0 and dt <= .25, "Use the step ledger, not sparse snapshots")
    cut = steps(stop, dt)
    v, h = read(v_path, stop, dt), read(h_path, stop, dt)
    require(len(v) == len(h), "Different horizons")
    require(v[0].keys() == h[0].keys(), "Different fields")
    cycles = []
    for k in range(1, cut//n+1):
        a, b = turn(v,k,n), turn(h,k,n)
        differences = [h[i]["inside"]-v[i]["inside"] for i in range((k-1)*n+1,k*n+1)]
        cycles.append(dict(turn=k, V=a, H=b, delta_mean_ms=b["mean_ms"]-a["mean_ms"],
                           h_lower_pct=100*sum(z < -EPS for z in differences)/n,
                           tie_pct=100*sum(abs(z) <= EPS for z in differences)/n,
                           h_higher_longest_ms=dt*longest(z > EPS for z in differences)))
    return dict(production=cycles, stop_ms=stop, step_ms=dt,
                last_three=stability(cycles),
                volume_V=volume_points(v[cut:]), volume_H=volume_points(h[cut:]),
                wash_V=wash(v[cut:], dt), wash_H=wash(h[cut:], dt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vertical", type=Path)
    parser.add_argument("horizontal", type=Path)
    parser.add_argument("--stop-ms", type=float, required=True)
    parser.add_argument("--step-ms", type=float, default=.25)
    args = parser.parse_args()
    try:
        result = paired(args.vertical, args.horizontal, args.stop_ms, args.step_ms)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
