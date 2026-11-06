#!/usr/bin/env python3
"""Re-run every idea's full flow, one at a time, after a change that stales their verdicts.

    python .ignore/scripts/recertify_all.py [--only 09,23] [--exclude 56] [--dry-run]

Reads each previous verdict from <out>/verdicts_before/, set aside before the rebuild. Appends one
JSON line per idea to <out>/results.jsonl and rewrites <out>/report.md, so a stopped run resumes where
it left off. Cheapest ideas go first, so most verdicts are fresh early. A flow's failure is
recorded, and the run continues. It waits while the machine is on battery. Verdicts are only read.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / ".ignore" / "benchmark_results" / "recert_2026-11-05"
OUTPUT = REPO / "playground" / "_output"
# A later idea reads this earlier idea's output, so it runs after it whatever their cost.
AFTER = {"35": "34"}


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def recorded_seconds(idea: str) -> float:
    state = OUTPUT / idea / "full" / "state.json"
    try:
        stages = json.loads(state.read_text(encoding="utf-8")).get("stages", {})
        return sum(v.get("seconds", 0) for v in stages.values() if isinstance(v, dict))
    except (OSError, ValueError, AttributeError):
        return 1e9


def on_battery() -> bool:
    """Ask Windows directly: a WMI query (Get-CimInstance) once hung this runner for hours."""
    import ctypes

    class PowerStatus(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

    status = PowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return False
    return status.ACLineStatus == 0


def verdict(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def order(ideas: list) -> list:
    ranked = sorted(ideas, key=recorded_seconds)
    for later, first in AFTER.items():
        a = next((i for i in ranked if i.startswith(later + "_")), None)
        b = next((i for i in ranked if i.startswith(first + "_")), None)
        if a and b and ranked.index(a) < ranked.index(b):
            ranked.remove(a)
            ranked.insert(ranked.index(b) + 1, a)
    return ranked


def write_report(rows: list, total: int) -> None:
    changed = [r for r in rows if r["before"] != r["after"]]
    lines = ["# Re-certification, 2026-11-05", "",
             f"{len(rows)} of {total} ideas finished. Verdict changed on {len(changed)}.", "",
             "| Idea | Before | After | Exit | Minutes | Integrity |", "|---|---|---|---:|---:|---|"]
    for r in rows:
        mark = " **changed**" if r["before"] != r["after"] else ""
        lines.append(f"| {r['idea']} | {r['before']} | {r['after']}{mark} | {r['exit']} | {r['seconds'] / 60:.1f} | {r['integrity']} |")
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", default="", help="comma-separated idea numbers")
    ap.add_argument("--exclude", default="56", help="comma-separated idea numbers")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    only = {x for x in args.only.split(",") if x}
    exclude = {x for x in args.exclude.split(",") if x}
    ideas = [p.parent.name for p in sorted((REPO / "playground").glob("[0-9][0-9]_*/run_all.bat"))]
    ideas = [i for i in ideas if i[:2] not in exclude and (not only or i[:2] in only)]
    ideas = order(ideas)
    if args.dry_run:
        for i in ideas:
            print(f"{recorded_seconds(i) / 60:7.1f} min  {i}")
        return 0

    results = OUT / "results.jsonl"
    rows = [json.loads(l) for l in results.read_text(encoding="utf-8").splitlines()] if results.is_file() else []
    done = {r["idea"] for r in rows}
    log(f"{len(ideas)} ideas, {len(done)} already done")
    for idea in ideas:
        if idea in done:
            continue
        while on_battery():
            log("on battery: waiting for mains power")
            time.sleep(300)
        before = verdict(OUT / "verdicts_before" / f"{idea}.json").get("verdict", "none")
        log(f"BEGIN {idea} (was {before}, recorded {recorded_seconds(idea) / 60:.1f} min)")
        t0 = time.perf_counter()
        launcher = REPO / "playground" / idea / "run_all.bat"
        # Some launchers refuse a long run without an explicit --full.
        argv = ["cmd.exe", "/c", str(launcher), "--force"]
        if "--full is required" in launcher.read_text(encoding="utf-8", errors="replace"):
            argv.append("--full")
        with (OUT / f"{idea}.log").open("w", encoding="utf-8", errors="replace") as fh:
            rc = subprocess.run(argv, cwd=REPO, stdout=fh, stderr=subprocess.STDOUT).returncode
        secs = time.perf_counter() - t0
        v = verdict(OUTPUT / idea / "full" / "verdict.json")
        fresh = v.get("finished_utc", "") >= dt.datetime.fromtimestamp(time.time() - secs - 5, dt.timezone.utc).isoformat()
        chk = subprocess.run([sys.executable, str(REPO / "playground" / "_shared" / "integrity.py"), idea], cwd=REPO,
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        head = next((l for l in chk.stdout.splitlines() if l.startswith(idea)), "")
        status = head.split(":")[1].strip() if ":" in head else f"exit {chk.returncode}"
        row = {"idea": idea, "before": before, "after": v.get("verdict", "none") if fresh else "NOT WRITTEN", "exit": rc,
               "seconds": round(secs, 1), "integrity": status, "detail": str(v.get("detail", ""))[:300],
               "finished": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        rows.append(row)
        with results.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        write_report(rows, len(ideas))
        flag = "  CHANGED" if row["before"] != row["after"] else ""
        log(f"END {idea} {row['before']} -> {row['after']}{flag} exit {rc} {secs / 60:.1f} min integrity {status}")
    log("RECERT_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
