#!/usr/bin/env python3
"""
Graduates a winning playground idea: a frozen copy, with its full-run data, under winning_ideas/.

  winning_ideas/<idea>/                  copy of playground/<idea>/ (no __pycache__)
  winning_ideas/_output/<idea>/full/     copy of playground/_output/<idea>/full/
  winning_ideas/<idea>/GRADUATION.md     where it came from, its verdict and integrity at copy time
  winning_ideas/<idea>/MANIFEST.sha256   sha256 of every copied file, relative to winning_ideas/
  playground/<idea>/GRADUATED.md         the marker left in the source; the source is not otherwise touched

The copy is a record, never run: its scripts find _shared and _output relative to playground/. Re-run an
idea from playground/. tests/lint/test_winning_ideas.py fails when a copy no longer matches its manifest.

Usage (the training venv runs integrity.py's imports):
  tools/training/.venv/Scripts/python.exe -B tools/docs/graduate_idea.py <idea> --evidence "<text>"
      [--confirms <idea>] [--confirmed-by <idea>] [--depends-on <idea> ...]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional

REPO = Path(__file__).resolve().parents[2]
SKIP_NAMES = {"__pycache__", ".pytest_cache"}
SKIP_SUFFIXES = {".pyc"}
MANIFEST = "MANIFEST.sha256"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def copied_files(root: Path) -> List[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file()
                  and not SKIP_NAMES.intersection(p.parts) and p.suffix not in SKIP_SUFFIXES)


def manifest_lines(winners: Path, idea: str) -> List[str]:
    """sha256sum format, so `cd winning_ideas && sha256sum -c <idea>/MANIFEST.sha256` checks it."""
    files = copied_files(winners / idea) + copied_files(winners / "_output" / idea)
    return [f"{sha256_of(p)}  {p.relative_to(winners).as_posix()}" for p in files if p.name != MANIFEST]


def write_lf(path: Path, lines: List[str]) -> None:
    """LF on every platform: sha256sum -c cannot read a CRLF manifest."""
    path.write_bytes("\n".join(lines).encode("utf-8"))


def integrity_summary(repo: Path, idea: str) -> str:
    done = subprocess.run([sys.executable, "-B", str(repo / "playground" / "_shared" / "integrity.py"), idea, "--json"],
                          cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return json.loads(done.stdout)[0]["summary"]


def git_head(repo: Path) -> str:
    done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True)
    return done.stdout.strip() or "unknown"


def graduate(repo: Path, idea: str, evidence: str, confirms: Optional[str] = None,
             confirmed_by: Optional[str] = None, depends_on: Optional[List[str]] = None,
             integrity: Callable[[Path, str], str] = integrity_summary,
             commit: Callable[[Path], str] = git_head, today: Optional[str] = None) -> Path:
    source = repo / "playground" / idea
    run = repo / "playground" / "_output" / idea / "full"
    winners = repo / "winning_ideas"
    verdict_path = run / "verdict.json"
    if not verdict_path.is_file():
        raise SystemExit(f"{idea}: no full-run verdict.json at {verdict_path}")
    verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
    if verdict.get("verdict") != "PASS":
        raise SystemExit(f"{idea}: only a full-run PASS graduates, this one is {verdict.get('verdict')}")
    summary = integrity(repo, idea)
    if summary.startswith("BROKEN"):
        raise SystemExit(f"{idea}: integrity is {summary}; re-run before graduating")
    if (winners / idea).exists() or (winners / "_output" / idea).exists():
        raise SystemExit(f"{idea}: already graduated; a graduated copy is frozen")

    ignore = shutil.ignore_patterns(*SKIP_NAMES, *(f"*{s}" for s in SKIP_SUFFIXES))
    shutil.copytree(source, winners / idea, ignore=ignore)
    shutil.copytree(run, winners / "_output" / idea / "full", ignore=ignore)

    today = today or dt.date.today().isoformat()
    sha = commit(repo)
    relation = ([f"- **Confirms:** `{confirms}` (`winning_ideas/{confirms}/`)"] if confirms else []) + \
               ([f"- **Confirmed by:** `{confirmed_by}` (`winning_ideas/{confirmed_by}/`)"] if confirmed_by else [])
    depends = ", ".join(f"`playground/{d}/`" for d in depends_on or []) or "none"
    write_lf(winners / idea / "GRADUATION.md", [
        f"# Graduation record: {idea}", "",
        f"- **Graduated:** {today}, from commit `{sha}`",
        f"- **Verdict:** {verdict['verdict']} {verdict.get('passed')}/{verdict.get('total')}, "
        f"full run finished {verdict.get('finished_utc')}",
        f"- **verdict.json sha256:** `{sha256_of(verdict_path)}`",
        f"- **Integrity at graduation:** {summary}",
        *relation,
        f"- **Evidence:** {evidence}",
        f"- **Runs with:** {depends} (tools or outputs this idea reads; they stay in playground/)", "",
        f"**Gate:** {verdict.get('gate')}", "",
        f"**Detail:** {verdict.get('detail')}", "",
        "## This is a frozen record", "",
        f"`winning_ideas/{idea}/` and `winning_ideas/_output/{idea}/full/` are byte copies of "
        f"`playground/{idea}/` and `playground/_output/{idea}/full/` at graduation. Paths inside `state.json` and "
        "`verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the "
        f"idea from `playground/{idea}/run_all.bat`. `{MANIFEST}` lists the sha256 of every copied file, and "
        "`tests/lint/test_winning_ideas.py` fails if one changes.", ""])
    write_lf(winners / idea / MANIFEST, manifest_lines(winners, idea) + [""])
    write_lf(source / "GRADUATED.md", [
        f"# Graduated: {idea}", "",
        f"This idea graduated to the winning ideas on {today} (commit `{sha}`).", "",
        f"- **Frozen copy:** [`winning_ideas/{idea}/`](../../winning_ideas/{idea}/GRADUATION.md), with its full-run data "
        f"in `winning_ideas/_output/{idea}/full/`",
        f"- **Verdict:** {verdict['verdict']} {verdict.get('passed')}/{verdict.get('total')}; integrity {summary.split(':')[0]}",
        *relation,
        f"- **Evidence:** {evidence}", "",
        "This folder stays the runnable one: re-run the idea here. Nothing was removed.", ""])
    return winners / idea


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Copy a winning playground idea into winning_ideas/.")
    ap.add_argument("idea", help="playground idea folder name, e.g. 09_recursive_node_wise_predictor")
    ap.add_argument("--evidence", required=True, help="why it is a winner (the confirming result)")
    ap.add_argument("--confirms", help="the idea this one confirms")
    ap.add_argument("--confirmed-by", help="the idea that confirms this one")
    ap.add_argument("--depends-on", nargs="*", default=[], help="ideas whose tools or outputs this one reads")
    a = ap.parse_args(argv)
    out = graduate(REPO, a.idea, a.evidence, a.confirms, a.confirmed_by, a.depends_on)
    print(f"graduated: {out.relative_to(REPO).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
