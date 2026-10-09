"""
Compare every playground idea by its verdict.json (PLAYGROUND_RULES.md section 6).

  python compare_all.py                 read existing verdicts, print one table
  python compare_all.py --run [args]    run every idea's run_all.bat first,
                                        forwarding args (e.g. --quick)

Reads reports/verdict.json (full runs) and reports/quick/verdict.json (smoke
runs); both are listed, marked by mode. Exit code: 1 if any idea reports ERROR
or a run_all.bat exit code disagrees with its verdict.json, else 0.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PLAYGROUND = Path(__file__).resolve().parents[1]
HEADERS = ("idea", "verdict", "passed", "mode", "age", "key metrics")


def ideas():
    return sorted(d for d in PLAYGROUND.iterdir() if d.is_dir() and d.name[:2].isdigit())


def age(iso):
    if not iso:
        return "-"
    secs = (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()
    return f"{secs / 3600:.1f} h" if secs >= 3600 else f"{secs / 60:.0f} min"


def verdict_row(idea: Path, vf: Path, exit_codes: dict) -> tuple:
    v = json.loads(vf.read_text(encoding="utf-8"))
    verdict = v.get("verdict", "?")
    mode = v.get("mode") or "-"
    ran = exit_codes.get(idea.name)
    # only check the file this run wrote (quick runs write reports/quick/)
    wrote_this = ran is not None and ((mode == "quick") == ("quick" in vf.parts))
    if wrote_this and ran != v.get("exit_code"):
        verdict += f" (bat exit {ran} != verdict exit {v.get('exit_code')}!)"
    passed = f"{v['passed']}/{v['total']}" if v.get("total") else "-"
    metrics = ", ".join(f"{k}={val}" for k, val in (v.get("key_metrics") or {}).items()) or "-"
    return (idea.name, verdict, passed, mode, age(v.get("finished_utc")), metrics)


def main(argv):
    forward = [a for a in argv if a != "--run"]
    exit_codes = {}
    if "--run" in argv:
        for d in ideas():
            print(f"\n######## {d.name} ########", flush=True)
            proc = subprocess.run(["cmd", "/c", str(d / "run_all.bat"), *forward])
            exit_codes[d.name] = proc.returncode
            print(f"######## {d.name}: exit {proc.returncode}", flush=True)

    rows = []
    out_dir = PLAYGROUND / "_output"
    for d in ideas():
        idea_out = out_dir / d.name
        files = [f for f in (idea_out / "full" / "verdict.json", idea_out / "quick" / "verdict.json")
                 if f.is_file()]
        if not files:
            rows.append((d.name, "NO VERDICT (not run)", "-", "-", "-", "-"))
        rows += [verdict_row(d, f, exit_codes) for f in files]

    widths = [max(len(str(r[i])) for r in rows + [HEADERS]) for i in range(5)]

    def line(r):
        return "  ".join(str(r[i]).ljust(widths[i]) for i in range(5)) + "  " + str(r[5])

    print("\n" + line(HEADERS))
    print("  ".join("-" * w for w in widths) + "  " + "-" * 11)
    for r in rows:
        print(line(r))
    counts = {}
    for r in rows:
        key = r[1].split(" ")[0]
        counts[key] = counts.get(key, 0) + 1
    print("\n" + ", ".join(f"{k}: {n}" for k, n in sorted(counts.items())))
    print("Only mode=full verdicts count as results (rule 5).")
    bad = any(r[1].startswith("ERROR") or "!=" in r[1] for r in rows)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
