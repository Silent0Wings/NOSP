"""
Compare every playground idea by its verdict.json (PLAYGROUND_RULES.md section 6).

  python compare_all.py                 read existing verdicts, print one table
  python compare_all.py --run [args]    run every idea's run_all.bat first,
                                        forwarding args (e.g. --quick)

Reads _output/<idea>/full/verdict.json and _output/<idea>/quick/verdict.json;
both are listed, marked by mode. Every idea also gets an `integrity` column from
the external checker (integrity.py, rule 10). A PASS/FAIL of an idea whose
integrity is BROKEN is shown as UNTRUSTED (PASS) / UNTRUSTED (FAIL) and counted
as UNTRUSTED, never as a result. REVIEW is printed but changes nothing.

Exit code: 1 if any idea reports ERROR, is BROKEN, or a run_all.bat exit code
disagrees with its verdict.json, else 0.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import integrity  # noqa: E402

PLAYGROUND = Path(__file__).resolve().parents[1]
HEADERS = ("idea", "verdict", "passed", "mode", "age", "integrity", "key metrics")
NCOL = len(HEADERS) - 1  # padded columns; key metrics is free text


def ideas():
    return sorted(d for d in PLAYGROUND.iterdir() if d.is_dir() and d.name[:2].isdigit())


def age(iso):
    if not iso:
        return "-"
    secs = (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()
    return f"{secs / 3600:.1f} h" if secs >= 3600 else f"{secs / 60:.0f} min"


def verdict_row(idea: Path, vf: Path, exit_codes: dict, integ: str) -> tuple:
    v = json.loads(vf.read_text(encoding="utf-8"))
    verdict = v.get("verdict", "?")
    mode = v.get("mode") or "-"
    ran = exit_codes.get(idea.name)
    # only check the file this run wrote (quick runs write _output/<idea>/quick/)
    wrote_this = ran is not None and ((mode == "quick") == ("quick" in vf.parts))
    if verdict in ("PASS", "FAIL") and integ.startswith("BROKEN"):
        verdict = f"UNTRUSTED ({verdict})"
    if wrote_this and ran != v.get("exit_code"):
        verdict += f" (bat exit {ran} != verdict exit {v.get('exit_code')}!)"
    passed = f"{v['passed']}/{v['total']}" if v.get("total") else "-"
    metrics = ", ".join(f"{k}={val}" for k, val in (v.get("key_metrics") or {}).items()) or "-"
    return (idea.name, verdict, passed, mode, age(v.get("finished_utc")), integ, metrics)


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
    broken = False
    out_dir = PLAYGROUND / "_output"
    for d in ideas():
        integ = integrity.summarize(integrity.check_idea(d))
        broken |= integ.startswith("BROKEN")
        short = integ if len(integ) <= 70 else integ[:67] + "..."
        idea_out = out_dir / d.name
        files = [f for f in (idea_out / "full" / "verdict.json", idea_out / "quick" / "verdict.json")
                 if f.is_file()]
        # A verdict withdrawn under rule 9 is renamed verdict.voided-*.json (plan void-fake-verdicts).
        # It is shown as VOID, never as a PASS/FAIL, and never counts as ERROR.
        for mode in ("full", "quick"):
            voided = sorted((idea_out / mode).glob("verdict.voided-*.json"))
            if voided and not (idea_out / mode / "verdict.json").is_file():
                rows.append((d.name, "VOID", "-", mode, "-", short, "fake data (rule 9)"))
        if not files and not any(r[0] == d.name for r in rows):
            rows.append((d.name, "NO VERDICT (not run)", "-", "-", "-", short, "-"))
        rows += [verdict_row(d, f, exit_codes, short) for f in files]

    widths = [max(len(str(r[i])) for r in rows + [HEADERS]) for i in range(NCOL)]

    def line(r):
        return "  ".join(str(r[i]).ljust(widths[i]) for i in range(NCOL)) + "  " + str(r[NCOL])

    print("\n" + line(HEADERS))
    print("  ".join("-" * w for w in widths) + "  " + "-" * 11)
    for r in rows:
        print(line(r))
    counts = {}
    for r in rows:
        key = r[1].split(" ")[0]
        counts[key] = counts.get(key, 0) + 1
    print("\n" + ", ".join(f"{k}: {n}" for k, n in sorted(counts.items())))
    print("Only mode=full verdicts count as results (rule 5), and only with integrity OK (rule 10).")
    bad = broken or any(r[1].startswith("ERROR") or "!=" in r[1] for r in rows)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
