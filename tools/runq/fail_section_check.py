"""Read-only check: does each FAIL / BLOCKED / INCOMPLETE run carry the failure-breakdown pieces? (2026-11-20)

For every run folder with a verdict.json whose verdict is FAIL, BLOCKED or INCOMPLETE, it reports whether the folder holds:
  - breakdown.json, valid under tools/runq/breakdown.py (the schema check);
  - a failure audit (failure_audit.json or failure_audit.md);
  - a guard report (guard_report.json anywhere under the run folder);
  and, inside the breakdown: a phase split (or a stated reason why none), a dominant phase, a class, and a
  break-even or headroom figure (the oracle gap, or a break_even_us entry).

PASS runs are skipped. The checker writes nothing into run folders.

Usage:
    python fail_section_check.py <run folder>                  one run
    python fail_section_check.py --all [--out FILE.tsv]        playground/_output/*/full and winning_ideas/_output/*/full
    python fail_section_check.py --all --strict                exit 1 if a run dated 2026-11-19 or later misses a piece

One output line per run:
    <idea> <verdict> breakdown=<yes/no> audit=<yes/no> guard_report=<yes/no> class=<value or missing> missing=<list>
Exit 0 always, unless --strict (then 1 when a run dated 2026-11-19 or later is missing a piece).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import breakdown as BD  # noqa: E402  (tools/runq/breakdown.py: the standard schema and validator)

REPO = Path(__file__).resolve().parents[2]
CHECKED = ("FAIL", "BLOCKED", "INCOMPLETE")
STRICT_FROM = "2026-11-19"  # runs dated on or after this day must carry every piece under --strict


def _load(path: Path) -> Optional[Dict[str, Any]]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def run_date(run: Path, verdict: Dict[str, Any]) -> str:
    """The run's day as YYYY-MM-DD: verdict finished_utc, else the verdict file's modified day."""
    fin = str(verdict.get("finished_utc") or "")
    if len(fin) >= 10 and fin[4] == "-" and fin[7] == "-":
        return fin[:10]
    ts = (run / "verdict.json").stat().st_mtime
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def check_breakdown(run: Path) -> Tuple[bool, List[str], Optional[str]]:
    """(valid standard breakdown present, missing pieces inside it, class value or None)."""
    missing: List[str] = []
    try:
        obj = BD.read_breakdown(run)
    except (FileNotFoundError, ValueError):
        return False, ["breakdown"], None
    if BD.validate(obj):
        return False, ["breakdown"], None

    # Phase split: at least one measured category, or a stated reason (notes or phase_split_reason).
    measured = [c for c in BD.CATEGORIES if obj["budget_us"].get(c) is not None]
    reason = obj.get("phase_split_reason") or ""
    stated = bool(str(obj.get("notes") or "").strip() or reason.strip())
    if measured:
        # Dominant phase: the largest measured category; it must cost something.
        top = max(measured, key=lambda c: obj["budget_us"][c])
        if obj["budget_us"][top] <= 0:
            missing.append("dominant_phase")
    elif not stated:
        missing.append("phase_split")

    # Break-even or headroom: the oracle gap, or an explicit break_even_us figure.
    if obj.get("oracle_gap") is None and obj.get("break_even_us") is None:
        missing.append("headroom")

    cls = obj.get("class")
    if cls is None:
        missing.append("class")
        return True, missing, None
    return True, missing, str(cls)


def check_run(run: Path, verdict: Dict[str, Any]) -> Dict[str, Any]:
    """The row for one run folder (no writes)."""
    idea = str(verdict.get("idea") or run.parent.name)
    v = str(verdict.get("verdict") or "")
    missing: List[str] = []

    bd_ok, bd_missing, cls = check_breakdown(run)
    if not bd_ok:
        missing.append("breakdown")
    else:
        missing += bd_missing
    missing_class = "missing" if cls is None else cls

    has_audit = (run / "failure_audit.json").is_file() or (run / "failure_audit.md").is_file()
    if not has_audit:
        missing.append("audit")
    has_guard = any(run.rglob("guard_report.json"))
    if not has_guard:
        missing.append("guard_report")

    return {
        "idea": idea, "verdict": v, "date": run_date(run, verdict), "folder": str(run),
        "breakdown": bd_ok, "audit": has_audit, "guard_report": has_guard,
        "class": missing_class, "missing": missing,
    }


def fmt(row: Dict[str, Any]) -> str:
    yn = lambda b: "yes" if b else "no"  # noqa: E731
    miss = ",".join(row["missing"]) if row["missing"] else "none"
    return (f"{row['idea']} {row['verdict']} breakdown={yn(row['breakdown'])} audit={yn(row['audit'])} "
            f"guard_report={yn(row['guard_report'])} class={row['class']} missing={miss}")


def all_runs(repo: Path) -> List[Path]:
    dirs: List[Path] = []
    for root in (repo / "playground" / "_output", repo / "winning_ideas" / "_output"):
        if root.is_dir():
            dirs += sorted(p for p in root.glob("*/full") if p.is_dir())
    return dirs


def collect(folders: List[Path]) -> List[Dict[str, Any]]:
    rows = []
    for folder in folders:
        v = _load(folder / "verdict.json")
        if v is None or str(v.get("verdict") or "") not in CHECKED:
            continue
        rows.append(check_run(folder, v))
    return rows


def write_tsv(rows: List[Dict[str, Any]], out: Path) -> None:
    head = ["idea", "verdict", "date", "breakdown", "audit", "guard_report", "class", "missing", "folder"]
    lines = ["\t".join(head)]
    for r in rows:
        lines.append("\t".join([r["idea"], r["verdict"], r["date"], "yes" if r["breakdown"] else "no",
                                "yes" if r["audit"] else "no", "yes" if r["guard_report"] else "no",
                                r["class"], ",".join(r["missing"]) or "none", r["folder"]]))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Read-only check of FAIL / BLOCKED / INCOMPLETE runs for breakdown pieces.")
    ap.add_argument("run", nargs="?", type=Path, help="one run folder (contains verdict.json)")
    ap.add_argument("--all", action="store_true", help="every */full folder of playground/_output and winning_ideas/_output")
    ap.add_argument("--out", type=Path, help="also write the table as TSV to this file (outside run folders)")
    ap.add_argument("--strict", action="store_true", help="exit 1 if a run dated 2026-11-19 or later misses a piece")
    ap.add_argument("--repo", type=Path, default=REPO, help="repository root (default: this repo)")
    a = ap.parse_args(argv)
    if a.all == (a.run is not None):
        ap.error("give one run folder, or --all (not both, not neither)")

    folders = all_runs(a.repo) if a.all else [a.run]
    rows = collect(folders)
    for r in rows:
        print(fmt(r))
    if not a.all and not rows:
        print(f"skipped: {a.run} has no FAIL, BLOCKED or INCOMPLETE verdict (or no verdict.json)")
    failed = [r for r in rows if r["missing"]]
    print(f"checked {len(rows)} FAIL/BLOCKED/INCOMPLETE runs; with a missing piece: {len(failed)}")
    if a.out:
        write_tsv(rows, a.out)
        print(f"wrote {a.out}")
    if a.strict and any(r["missing"] and r["date"] >= STRICT_FROM for r in rows):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
