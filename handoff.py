"""Validate and publish one small, reviewed Fluent result using Git and Python 3.9+."""
import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REMOTE = "https://github.com/silverlightming/fluent.git"
FILES = ("summary.md", "metrics.csv")
FIELDS = "metric,model,weight_pct,cohort,age_ms,unit,vertical,horizontal,delta_h_minus_v,quality".split(",")
PRIVATE = re.compile(r"(?i)(?:[a-z]:[\\/]|/(?:users|home|mnt|workspace)/|https?://|[\w.+-]+@[\w.-]+\.\w+|github_pat_|gh[pousr]_|-----BEGIN .*PRIVATE KEY|bearer\s+\S+)")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, stdout=subprocess.PIPE,
                          encoding="utf-8", errors="replace").stdout.strip()


def current(root):
    code = (root / "CURRENT").read_text(encoding="utf-8").strip()
    require(re.fullmatch(r"F[0-9]{3,8}", code), "Invalid CURRENT")
    require((root / "tasks" / (code + ".md")).is_file(), "Task file missing")
    return code


def state(root, code):
    require(re.fullmatch(r"F[0-9]{3,8}", code), "Invalid ID")
    obj = json.loads((root / "status" / (code + ".json")).read_text(encoding="utf-8"))
    require(obj.get("task") == code and obj.get("state") in ("pending", "submitted", "reviewed"),
            "Task and status do not match")
    return obj["state"]


def require_pending(root, code):
    """Keep an already started F011 returnable only alongside F012."""
    active = current(root)
    if code != active:
        require((active, code) == ("F012", "F011"), "Not a returnable task")
        original = "b2089ce90a457dc05d50ade2eb558414e4579a122f3a82ed81a23d3706e50aea"
        task = root / "tasks/F011.md"
        require(not task.is_symlink() and hashlib.sha256(task.read_bytes()).hexdigest() == original,
                "Original F011 task changed")
    require(state(root, code) == "pending" and not (root / "results" / code).exists(),
            "Already submitted or result directory exists")


def number(s):
    require(re.fullmatch(r"[+-]?(?:[0-9]{1,15}(?:\.[0-9]{0,18})?|\.[0-9]{1,18})(?:[eE][+-]?[0-9]{1,2})?", s),
            "Expected a finite number")
    return Decimal(s)


def validate_csv(data, code):
    reader = csv.reader(io.StringIO(data, newline=""), strict=True)
    require(next(reader, []) == FIELDS, "Invalid CSV header")
    seen = set()
    measured = set()
    for i, row in enumerate(reader, start=2):
        msg = f"Invalid or inconsistent metrics.csv row {i}"
        require(len(row) == len(FIELDS), msg)
        metric, model, weight, cohort, age, unit, v, h, d, quality = row
        require(all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,79}", t) for t in (metric, model, cohort)), msg)
        require(unit in ("ms", "pct", "count", "ratio") and quality in ("observed", "estimated", "unavailable"), msg)
        w, a = number(weight), number(age) if age else None
        require(0 <= w <= 100 and (a is None or a >= 0), msg)
        key = metric, model, w, cohort, a, unit
        require(key not in seen, "Duplicate metric at row " + str(i))
        seen.add(key)
        if quality == "unavailable":
            require(v == h == d == "", msg)
            continue
        x, y, delta = map(number, (v, h, d))
        require(abs(y - x - delta) <= Decimal("0.000001"), msg + " (H minus V)")
        if unit == "pct":
            require(0 <= x <= 100 and 0 <= y <= 100, msg)
        if unit == "count":
            require(all(k >= 0 and k == int(k) for k in (x, y)), msg)
        if unit == "ms":
            require(min(x, y) >= 0, msg)
        measured.add(key)
    require(measured, "No numerical results")
    if code == "F001":
        for model in ("rebound", "reversible"):
            for metric, age, unit in (("net_exit", 30, "pct"), ("net_exit", 40, "pct"), ("residence_end", 40, "ms")):
                require((metric, model, 5, "first_turn", age, unit) in seen, f"Missing F001 row {metric}/{model}/{age}")
    return len(seen)


def checked(path, code, exact=True):
    require(path.is_dir() and not path.is_symlink(), "Use a separate export folder")
    if exact:
        require({p.name for p in path.iterdir()} == set(FILES), "Export only summary.md and metrics.csv")
    data = {}
    for name in FILES:
        file = path / name
        require(file.is_file() and not file.is_symlink() and 0 < file.stat().st_size <= 512000, "Invalid " + name)
        text = file.read_text(encoding="utf-8-sig")
        require(not PRIVATE.search(text) and "\x00" not in text, "Remove paths, links or sensitive content from " + name)
        data[name] = text.encode("utf-8")
    summary = data["summary.md"].decode()
    require(re.search(r"(?<![A-Za-z0-9])" + code + r"(?![A-Za-z0-9])", summary) and len(summary.strip()) > 24,
            "Include the correct task ID and a meaningful summary")
    validate_csv(data["metrics.csv"].decode(), code)
    return data


def inventory(data):
    return {name: {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()} for name, raw in data.items()}


def dump(path, obj):
    path.write_bytes((json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode())


def verify(root, code):
    require(state(root, code) in ("submitted", "reviewed"), "No submitted results for " + code)
    dest = root / "results" / code
    require({p.name for p in dest.iterdir()} == {*FILES, "manifest.json"}, "Unexpected result files")
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    require(manifest["task"] == code and manifest["files"] == inventory(checked(dest, code, False)), "Manifest mismatch")
    return manifest


def publish(code, data):
    require_pending(ROOT, code)
    base = git(ROOT, "rev-parse", "HEAD")
    with tempfile.TemporaryDirectory(prefix="fluent-handoff-") as tmp:
        root = Path(tmp) / "exchange"
        git(tmp, "clone", "--quiet", "--depth=1", "--single-branch", "--branch", "main", REMOTE, str(root))
        require(git(root, "rev-parse", "HEAD") == base, "main changed. Sync and check the task again.")
        require_pending(root, code)
        dest = root / "results" / code
        require(not (root / "results").is_symlink() and not (root / "status").is_symlink(), "Invalid result path")
        dest.mkdir(parents=True, exist_ok=False)
        for name, content in data.items():
            (dest / name).write_bytes(content)
        dump(dest / "manifest.json", {"task": code, "base_commit": base,
             "submitted_utc": datetime.now(timezone.utc).isoformat(), "files": inventory(data)})
        status = f"status/{code}.json"
        require(not (root / status).is_symlink(), "Invalid status file")
        dump(root / status, {"task": code, "state": "submitted", "manifest": f"results/{code}/manifest.json"})
        verify(root, code)
        allowed = {status, *(f"results/{code}/{name}" for name in (*FILES, "manifest.json"))}
        git(root, "add", "--", *sorted(allowed))
        require(set(git(root, "diff", "--cached", "--name-only").splitlines()) == allowed, "Unexpected staged files")
        git(root, "commit", "-q", "-m", "Submit reviewed summary for " + code)
        commit = git(root, "rev-parse", "HEAD")
        git(root, "push", "origin", "HEAD:refs/heads/main")
        require(git(root, "ls-remote", "origin", "refs/heads/main").split()[0] == commit,
                "Remote changed after push. Check the result before retrying.")
        print(code, "submitted", commit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("status")
    commands.add_parser("verify").add_argument("task")
    for name in ("check", "publish"):
        cmd = commands.add_parser(name)
        cmd.add_argument("task")
        cmd.add_argument("directory", type=Path)
        if name == "publish":
            cmd.add_argument("--reviewed", required=True, action="store_true", help="Confirmed suitable for public upload")
    args = parser.parse_args()
    code = current(ROOT)
    if args.action == "status":
        print(code, state(ROOT, code), "tasks/" + code + ".md")
    elif args.action == "verify":
        print(json.dumps(verify(ROOT, args.task), indent=2))
    else:
        code = args.task
        require_pending(ROOT, code)
        data = checked(args.directory, code)
        if args.action == "check":
            print("Validated locally, no upload.", json.dumps(inventory(data), indent=2))
        else:
            publish(code, data)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, csv.Error, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
