"""Offline decomposition from the archived F004 table, no raw trajectory data or solver."""
import csv
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from handoff import verify


def check():
    manifest = verify(ROOT, "F004")
    if manifest["base_commit"] != "1af3dc33e6b5733df5f1e8140233a8192f21cbf7":
        raise ValueError("Unexpected F004 task base")
    with (ROOT / "results/F004/metrics.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    bad = [(r["metric"], r["model"]) for r in rows if r["quality"] == "unavailable"]
    if len(rows) != 1002 or sorted(bad) != [("weakshear_near_duration",m) for m in ("air5","noair")]:
        raise ValueError("Check F004 coverage")
    print("F004 verified: 1000 numeric rows, 2 missing continuous shear rows")
    print("source      model       arrival30_pp   exit40_pp   mix_pp   residual_pp")
    for cohort in ("first_neck", "early_neck"):
        for model in ("noair", "air5"):
            def get(metric, age):
                pick = [r for r in rows if r["metric"] == metric and r["model"] == model
                        and r["cohort"] == cohort and r["age_ms"] == str(age)
                        and r["weight_pct"] == "5" and r["unit"] == "pct"]
                if len(pick) != 1:
                    raise ValueError((metric, age, cohort, model))
                return [float(pick[0][side])/100 for side in ("vertical", "horizontal")]

            f = get("first_exit",30)
            s = get("sleeve_in_share",30)
            p = get("sleeve_in_out40_cond",40)
            F = get("first_exit",40)
            # All exits through the sleeve-end plane. No observed re-entry in this horizon.
            a = [f[i]+s[i] for i in range(2)]
            b = [(f[i]+s[i]*p[i])/a[i] for i in range(2)]
            c = [(F[i]-f[i]-s[i]*p[i])/(1-a[i]) for i in range(2)]
            if not all(0 <= x <= 1 for x in a+b+c):
                raise ValueError("Invalid fraction")
            composition = (a[1]-a[0])*(sum(b)-sum(c))/2
            remain = (b[1]-b[0])*sum(a)/2 + (c[1]-c[0])*(1-sum(a)/2)
            if abs(composition + remain - (F[1]-F[0])) > 1e-12:
                raise ValueError("Mass breakdown does not close")
            print(f"{cohort:11} {model:8}", *(f"{100*x:11.5f}" for x in
                  (a[1]-a[0], F[1]-F[0], composition, remain)))


if __name__ == "__main__":
    check()
