"""Builds a throwaway fixture repo for the viewer tests (no real executable runs)."""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

VIEWER = Path(__file__).resolve().parents[2] / "tools" / "viewer"
if str(VIEWER) not in sys.path:
    sys.path.insert(0, str(VIEWER))

PNG_1x1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")

VERIFY_OK = """verify fake: level 0 'only', 3 steps x 2 invariants
  step invariant                            result detail
       0 partition is complete                ok     4 + 4 = 8
       0 cost is finite                       ok     cost = 1
       1 partition is complete                ok     4 + 4 = 8
       1 cost is finite                       n/a
       2 partition is complete                ok     4 + 4 = 8
       2 cost is finite                       ok     cost = 2
VERIFY OK (3 steps, 6 checks: 5 pass, 0 red, 1 n/a, 1 level(s))
"""

VERIFY_FAILED = """verify fake: level 0 'only', 20 steps x 2 invariants
  step invariant                            result detail
      11 partition is complete                ok     4 + 4 = 8
      12 partition is complete                RED    3 + 4 = 7 of 8
      12 cost is finite                       ok     cost = 1
FAIL invariant 'partition is complete' at level 0 step 12: 3 + 4 = 7 of 8
VERIFY FAILED: 1 red invariant(s) in 3 checks over 20 steps
"""

VERIFY_TRUNCATED = """verify fake: level 0 'only', 3 steps x 2 invariants
  step invariant                            result detail
       0 partition is complete                ok     4 + 4 = 8
"""


def write(p: Path, text, binary: bool = False) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    if binary:
        p.write_bytes(text)
    else:
        p.write_text(text, encoding="utf-8")
    return p


def make_repo(root: Path) -> Path:
    rows = [
        {"target": "fake_verify", "exe": "fake_verify.bat", "rel_path": "examples/x/fake_verify.bat",
         "category": "Cat A", "folder": "x", "title": "Fake verify", "summary": "prints VERIFY OK", "keys": "",
         "order": 10, "example_id": "fake", "moved_from": "", "smoke": True, "verify": True},
        {"target": "fake_sleep", "exe": "fake_sleep.bat", "rel_path": "examples/x/fake_sleep.bat",
         "category": "Cat A", "folder": "x", "title": "Fake sleep", "summary": "sleeps", "keys": "",
         "order": 20, "example_id": "sleep", "moved_from": "", "smoke": True, "verify": True},
        {"target": "fake_legacy", "exe": "fake_legacy.bat", "rel_path": "examples/y/fake_legacy.bat",
         "category": "Cat B", "folder": "y", "title": "Fake legacy demo", "summary": "smoke only", "keys": "",
         "order": 30, "example_id": "", "moved_from": "", "smoke": True, "verify": False},
    ]
    write(root / "build/examples/examples_manifest.json",
          json.dumps({"schema": "nosp.examples.manifest", "version": 1, "count": len(rows), "examples": rows}))
    ok_lines = "\n".join(f"echo {l}" if l.strip() else "echo." for l in VERIFY_OK.strip().splitlines())
    write(root / "build/examples/x/fake_verify.bat", "@echo off\r\n" + ok_lines.replace("\n", "\r\n") + "\r\nexit /b 0\r\n")
    write(root / "build/examples/x/fake_sleep.bat", "@echo off\r\necho sleeping\r\nping -n 60 127.0.0.1 >nul\r\nexit /b 0\r\n")
    write(root / "build/examples/y/fake_legacy.bat", "@echo off\r\necho SMOKE OK\r\nexit /b 0\r\n")

    pg = root / "playground"
    out = pg / "_output"

    def idea(name, title, mode=None, verdict=None, stages=None, png=False, report=None):
        write(pg / name / "README.md", f"# {title}\n")
        write(pg / name / "run_all.bat", "@echo off\r\nexit /b 4\r\n")
        if mode:
            v = {"idea": name, "verdict": verdict, "exit_code": {"PASS": 0, "FAIL": 4, "INCOMPLETE": 3,
                                                                 "NOT_IMPLEMENTED": 3, "ERROR": 1}[verdict],
                 "gate": "metric >= 1 on every seed", "passed": 1 if verdict == "PASS" else 0, "total": 1,
                 "key_metrics": {"m": 1.5}, "mode": mode, "report": report,
                 "detail": "stopped early: G1 below 1 %" if verdict == "FAIL" else "every seed passes",
                 "finished_utc": "2026-10-15T12:00:00+00:00"}
            write(out / name / mode / "verdict.json", json.dumps(v))
            write(out / name / mode / "state.json", json.dumps(
                {"fingerprint": "x", "stages": {s: {"seconds": 2.0, "metrics": {}, "outputs": {}} for s in (stages or [])}}))
            if png:
                write(out / name / mode / "02_plots" / "a.png", PNG_1x1, binary=True)
                write(out / name / mode / "02_plots" / "b.png", PNG_1x1, binary=True)
                write(out / name / mode / "02_plots" / "notes.md", "# Notes\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
                write(out / name / mode / "02_plots" / "plots.log", "ok\n")

    idea("01_pass", "Passing idea", "full", "PASS", ["dataset", "plots"], png=True)
    idea("02_fail", "Failing idea", "full", "FAIL", ["dataset"])
    idea("03_quick", "Quick only idea", "quick", "PASS", ["dataset"])
    idea("04_ni", "Not implemented idea", "full", "NOT_IMPLEMENTED", [])
    idea("05_none", "Never run idea")
    write(pg / "_shared" / "x.py", "")  # not an idea (no two-digit prefix)
    return root
