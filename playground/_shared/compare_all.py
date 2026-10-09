"""
Compare every playground idea by its reports/verdict.json (PLAYGROUND_RULES.md
section 6).

  python compare_all.py                 read existing verdicts, print one table
  python compare_all.py --run [args]    run every idea's run_all.bat first,
                                        forwarding args (e.g. --quick)

Exit code: 1 if any idea reports ERROR (or its run_all.bat exit code disagrees
with its verdict.json), else 0.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PLAYGROUND = Path(__file__).resolve().parents[1]


def ideas():
    return sorted(d for d in PLAYGROUND.iterdir() if d.is_dir() and d.name[:2].isdigit())


def age(iso):
    if not iso:
        return "-"
    secs = (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()
    return f"{secs / 3600:.1f} h" if secs >= 3600 else f"{secs / 60:.0f} min"


def main(argv):
    run = "--run" in argv
    forward = [a for a in argv if a != "--run"]
    bad = False
    exit_codes = {}

    if run:
        for d in ideas():
            print(f"\n######## {d.name} ########", flush=True)
            proc = subprocess.run(["cmd", "/c", str(d / "run_all.bat"), *forward])
            exit_codes[d.name] = proc.returncode
            print(f"######## {d.name}: exit {proc.returncode}", flush=True)

    rows = []
    for d in ideas():
        vf = d / "reports" / "verdict.json"
        if not vf.is_file():
            rows.append((d.name, "NO VERDICT (not run)", "-", "-", "-", "-"))
            continue
        v = json.loads(vf.read_text(encoding="utf-8"))
        verdict = v.get("verdict", "?")
        if verdict == "ERROR":
            bad = True
        if d.name in exit_codes and exit_codes[d.name] != v.get("exit_code"):
            verdict += f" (bat exit {exit_codes[d.name]} != verdict exit {v.get('exit_code')}!)"
            bad = True
        pt = f"{v['passed']}/{v['total']}" if v.get("total") else "-"
        km = ", ".join(f"{k}={val}" for k, val in (v.get("key_metrics") or {}).items()) or "-"
        rows.append((d.name, verdict, pt, v.get("mode") or "-", age(v.get("finished_utc")), km))

    headers = ("idea", "verdict", "passed", "mode", "age", "key metrics")
    widths = [max(len(str(r[i])) for r in rows + [headers]) for i in range(5)]
    line = lambda r: "  ".join(str(r[i]).ljust(widths[i]) for i in range(5)) + "  " + str(r[5])
    print("\n" + line(headers))
    print("  ".join("-" * w for w in widths) + "  " + "-" * 11)
    for r in rows:
        print(line(r))
    counts = {}
    for r in rows:
        counts[r[1].split(" ")[0]] = counts.get(r[1].split(" ")[0], 0) + 1
    print("\n" + ", ".join(f"{k}: {n}" for k, n in sorted(counts.items())))
    print("Only mode=full verdicts count as results (rule 5).")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
