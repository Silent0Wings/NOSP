"""Replay smoke of a NOSP tree (the stage, an MSI extract, or the repo): every runnable winner's feature is loaded
on its recorded data and run for a few frames with a screenshot, the way the menu does it (--gui-smoke).

The first 16 features cover the first 24 winners (59 runs in 09's feature, 61 in 47's, 62 in 56's, 81 in 75's, 160 and 165 in
149's, 147 in 145's, 162 in 146's). Also photographs the Training dependencies screen.

Usage: python -I tools/package/smoke_replay.py --root TREE [--cwd DIR] --shots DIR [--features 09,47] [--timeout 300]
  --root  the tree holding build/bin/nosp_app.exe
  --cwd   the working directory of the runs (default: --root); a folder outside the tree tests the exe-folder fallback
Exit 0 when every run printed SMOKE OK and wrote its screenshot; also checks the tree gained no files (read-only use).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

FEATURES = ["plain", "168", "171", "174", "145", "149", "125", "169", "146", "175", "164", "09", "47", "56", "75", "157", "14", "183", "212", "205", "213", "220", "222", "223", "232", "231", "238"]
SCREENS = ["start", "deps"]


def listing(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def run(exe: Path, args: list[str], cwd: Path, log: Path, timeout: int) -> tuple[int, float, str]:
    t0 = time.time()
    with open(log, "wb") as out:
        p = subprocess.Popen([str(exe), *args], cwd=str(cwd), stdout=out, stderr=subprocess.STDOUT)
        try:
            rc = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # only this run's process tree (never another NOSP window)
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
            p.wait(timeout=30)
            rc = -9
    return rc, time.time() - t0, log.read_text(encoding="utf-8", errors="replace")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--cwd", type=Path)
    ap.add_argument("--shots", type=Path, required=True)
    ap.add_argument("--features", default=",".join(FEATURES))
    ap.add_argument("--screens", default=",".join(SCREENS))
    ap.add_argument("--frames", type=int, default=150)
    ap.add_argument("--timeout", type=int, default=300)
    a = ap.parse_args()
    root = a.root.resolve()
    cwd = (a.cwd or a.root).resolve()
    exe = root / "build" / "bin" / "nosp_app.exe"
    if not exe.is_file():
        print(f"smoke: no app at {exe}", file=sys.stderr)
        return 2
    a.shots.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    before = listing(root)
    results = []
    jobs = [("feature", f) for f in a.features.split(",") if f] + [("screen", s) for s in a.screens.split(",") if s]
    for kind, name in jobs:
        shot = (a.shots / f"{kind}_{name}.png").resolve()
        if shot.exists():
            shot.unlink()
        if kind == "feature":
            args = ["--gui-smoke", str(a.frames), "--gui-smoke-feature", name, "--gui-smoke-shot", shot.as_posix()]
        else:
            args = ["--gui-smoke-screen", name, "--gui-smoke-shot", shot.as_posix()]
        rc, secs, text = run(exe, args, cwd, a.shots / f"{kind}_{name}.log", a.timeout)
        ok = rc == 0 and shot.is_file() and (kind == "screen" or "SMOKE OK" in text)
        notes = [l.strip() for l in text.splitlines() if "missing" in l.lower() or "error" in l.lower() or "failed" in l.lower()]
        results.append({"kind": kind, "name": name, "ok": ok, "rc": rc, "seconds": round(secs, 1), "shot": str(shot), "notes": notes[:5]})
        print(f"  {kind:7s} {name:6s} {'PASS' if ok else 'FAIL'} rc={rc} {secs:5.1f} s" + (f"  {notes[0][:150]}" if notes and not ok else ""),
              flush=True)
    gained = sorted(listing(root) - before)
    (a.shots / "smoke_report.json").write_text(json.dumps({"root": str(root), "cwd": str(cwd), "results": results,
                                                           "gained_files": gained}, indent=1), encoding="utf-8")
    failed = [r for r in results if not r["ok"]]
    print(f"smoke: {len(results) - len(failed)} of {len(results)} passed (root {root}, working dir {cwd})")
    if gained:
        print(f"smoke: the tree gained {len(gained)} files (the app must not write there): {gained[:5]}")
    return 0 if not failed and not gained else 1


if __name__ == "__main__":
    sys.exit(main())
