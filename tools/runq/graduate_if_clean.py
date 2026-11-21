#!/usr/bin/env python3
"""Decides from the files whether a full-run PASS is CLEAN (PLAYGROUND_RULES.md section 11) and graduates it with
--apply. Without --apply it writes nothing.

  python tools/runq/graduate_if_clean.py <idea> [--apply] [--repo PATH]

Checks, each printed as PASS / FAIL / NOTE with its evidence:
  verdict    playground/_output/<idea>/full/verdict.json: verdict PASS and mode full
  hardware   full/hardware_run.json status VALID, and no HARDWARE_INVALID flag (tools/runq/state/flags/)
  integrity  playground/_shared/integrity.py: not BROKEN (OK and REVIEW pass; REVIEW is printed as a NOTE)
  arms       full/reported_arms.json (written by tools/runq/reported_arms.py): no real arm reported faster than
             the gated one; a faster sibling that is a graduated winner is a NOTE; an invalid file is a FAIL.
             Without that file: the verdict's "unearned" field (empty = clean). With neither: "cannot tell",
             which is NOT clean
  gate       declared by the owner: a configs/*.json "gate.declared" true, or a gate_status / gate text with
             DECLARED or declared; and no PROPOSED anywhere
  pictures   the run's pictures.json is checked and ok (owner rule 2026-11-21; runs ended before the cut-over and
             non-rendering ideas pass; --no-pictures-reason WHY overrides and is recorded)
  graduated  not graduated yet: no winning_ideas/<idea>, no playground GRADUATED.md, no "graduated" in the catalog

Output ends with CLEAN, or with NOT CLEAN: park for the owner (exit 4; the FAIL lines are the reasons).
--apply and CLEAN: calls tools/docs/graduate_idea.py <idea> --evidence "<one line from the verdict>".
Exit 0 clean, 4 not clean, 2 cannot run (no idea folder, unreadable files, graduate_idea failed).
The catalog's "graduated" field and the docs regeneration stay the main session's step (PLAYGROUND_RULES.md 11).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional

import pictures
from reported_arms import decide, read_reported_arms, sibling_notes, validate

REPO = Path(__file__).resolve().parents[2]
VENV_PY = REPO / "tools" / "training" / ".venv" / "Scripts" / "python.exe"
FLAG_SUFFIX = "HARDWARE_INVALID"


@dataclass
class Check:
    name: str
    ok: bool
    evidence: str
    note: bool = False      # printed as NOTE (a pass that the owner should see)
    override: bool = False  # passed only by --no-pictures-reason

    def line(self) -> str:
        level = "NOTE" if (self.ok and self.note) else ("PASS" if self.ok else "FAIL")
        return f"{level} {self.name}: {self.evidence}"


def load_json(path: Path) -> Optional[dict]:
    """The JSON object in path; None when the file is missing; ValueError when it does not parse to an object."""
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object")
    return data


def python_for(repo: Path) -> str:
    venv = repo / "tools" / "training" / ".venv" / "Scripts" / "python.exe"
    return str(venv if venv.is_file() else sys.executable)


def integrity_summary(repo: Path, idea: str) -> str:
    """integrity.py's summary for the idea (OK / REVIEW: ... / BROKEN: ...), from its --json output."""
    done = subprocess.run([python_for(repo), "-B", str(repo / "playground" / "_shared" / "integrity.py"), idea, "--json"],
                          cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return str(json.loads(done.stdout)[0]["summary"])
    except (ValueError, IndexError, KeyError, TypeError):
        return f"UNKNOWN: integrity output unreadable (exit {done.returncode})"


def check_verdict(verdict: Optional[dict]) -> Check:
    if verdict is None:
        return Check("verdict", False, "no full/verdict.json")
    word, mode = verdict.get("verdict"), verdict.get("mode")
    ev = f"{word} {verdict.get('passed')}/{verdict.get('total')}, mode {mode}"
    return Check("verdict", word == "PASS" and mode == "full", ev)


def check_hardware(run_dir: Path, idea: str, flags_dir: Path) -> Check:
    hw = load_json(run_dir / "hardware_run.json")
    if hw is None:
        return Check("hardware", False, "no full/hardware_run.json")
    status = str(hw.get("status") or "")
    flag = flags_dir / f"{idea}__full.{FLAG_SUFFIX}"
    if status != "VALID":
        return Check("hardware", False, f"record status is {status!r}, not VALID")
    if flag.is_file():
        return Check("hardware", False, f"flag {flag.name} is set: {flag.read_text(encoding='utf-8').strip()}")
    return Check("hardware", True, "record VALID, no HARDWARE_INVALID flag")


def check_integrity(summary: str) -> Check:
    head = summary.split(":", 1)[0].strip()
    if head == "OK":
        return Check("integrity", True, "OK")
    if head == "REVIEW":
        return Check("integrity", True, summary, note=True)
    return Check("integrity", False, summary)


def check_arms(run: Path, repo: Path, verdict: Optional[dict]) -> Check:
    try:
        arms = read_reported_arms(run)
    except ValueError as e:
        return Check("arms", False, f"invalid reported_arms.json: {e}")
    if arms is not None:
        problems = validate(arms)
        if problems:
            return Check("arms", False, "invalid reported_arms.json: " + "; ".join(problems))
        clean, reason = decide(arms, repo)
        return Check("arms", clean, reason, note=bool(sibling_notes(arms, repo)))
    if verdict is None or "unearned" not in verdict:
        return Check("arms", False, "cannot tell: no reported_arms.json and no 'unearned' field: "
                                    "write one with tools/runq/reported_arms.py")
    val = verdict["unearned"]
    if not val:
        return Check("arms", True, "no arm reported faster than the gated one")
    return Check("arms", False, f"reported unearned: {json.dumps(val)}")


def gate_declared(configs: List[dict], verdict: Optional[dict]) -> Check:
    texts: List[str] = []
    flags: List[bool] = []
    sources = [c for c in configs] + ([verdict] if verdict else [])
    for src in sources:
        g = src.get("gate")
        if isinstance(g, dict) and isinstance(g.get("declared"), bool):
            flags.append(g["declared"])
        elif isinstance(g, str):
            texts.append(g)
        if isinstance(src.get("gate_status"), str):
            texts.append(src["gate_status"])
        # some flows keep the flag at the top level of the config ("declared": true, with a declared_note)
        if isinstance(src.get("declared"), bool):
            flags.append(src["declared"])
    if any("PROPOSED" in t for t in texts):
        return Check("gate", False, "gate is PROPOSED: " + "; ".join(t for t in texts if "PROPOSED" in t)[:200])
    if any(re.search(r"DECLARED|declared", t) for t in texts) or any(flags):
        return Check("gate", True, "declared" + (" (gate.declared true)" if any(flags) else " (gate text)"))
    if flags and not any(flags):
        return Check("gate", False, "gate.declared is false")
    return Check("gate", False, "no declared gate found (no gate.declared true, no DECLARED gate_status)")


def check_graduated(repo: Path, idea: str) -> Check:
    marks = []
    if (repo / "winning_ideas" / idea).exists():
        marks.append("winning_ideas/ copy exists")
    if (repo / "playground" / idea / "GRADUATED.md").is_file():
        marks.append("GRADUATED.md in playground")
    cat = load_json(repo / "doc" / "ideas" / "catalog.json") or {}
    for e in cat.get("ideas") or []:
        if isinstance(e, dict) and e.get("id") == idea and e.get("graduated"):
            marks.append("catalog 'graduated' set")
    if marks:
        return Check("graduated", False, "already graduated: " + ", ".join(marks))
    return Check("graduated", True, "not graduated yet")


def check_pictures(repo: Path, idea: str, override: Optional[str]) -> Check:
    """The owner's screenshot rule (2026-11-21): the full run's pictures are checked and ok (tools/runq/pictures.py)."""
    g = pictures.gate(repo, idea, "full", override)
    return Check("pictures", g.ok, g.text, note=g.override_used, override=g.override_used)


def evaluate(repo: Path, idea: str, integrity: Callable[[Path, str], str] = integrity_summary,
             no_pictures_reason: Optional[str] = None) -> List[Check]:
    idea_dir = repo / "playground" / idea
    if not idea_dir.is_dir():
        raise OSError(f"no such playground folder: {idea_dir}")
    run = repo / "playground" / "_output" / idea / "full"
    verdict = load_json(run / "verdict.json")
    configs = []
    for c in sorted((idea_dir / "configs").glob("*.json")):
        try:
            cfg = load_json(c)
        except ValueError:
            cfg = None
        if cfg:
            configs.append(cfg)
    flags_dir = repo / "tools" / "runq" / "state" / "flags"
    return [
        check_verdict(verdict),
        check_hardware(run, idea, flags_dir),
        check_integrity(integrity(repo, idea)),
        check_arms(run, repo, verdict),
        gate_declared(configs, verdict),
        check_graduated(repo, idea),
        check_pictures(repo, idea, no_pictures_reason),
    ]


def is_clean(checks: List[Check]) -> bool:
    return all(c.ok for c in checks)


def one_line(text: str, limit: int = 300) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= limit else s[:limit - 3] + "..."


def run_graduate(repo: Path, idea: str, evidence: str) -> int:
    """tools/docs/graduate_idea.py, called (never edited here); its own output goes to this process's output."""
    cmd = [python_for(repo), "-B", str(repo / "tools" / "docs" / "graduate_idea.py"), idea, "--evidence", evidence]
    return subprocess.run(cmd, cwd=repo).returncode


def main(argv: Optional[List[str]] = None, repo: Path = REPO,
         integrity: Callable[[Path, str], str] = integrity_summary,
         graduate: Callable[[Path, str, str], int] = run_graduate) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("idea", help="idea folder name, e.g. 157_grid_classifier_offset_bins")
    ap.add_argument("--apply", action="store_true", help="graduate when every check is clean (otherwise write nothing)")
    ap.add_argument("--no-pictures-reason", metavar="WHY",
                    help="main session only: graduate although the run pictures are unchecked; written into pictures.json")
    ap.add_argument("--repo", type=Path, default=repo)
    a = ap.parse_args(argv)
    idea = Path(a.idea).name
    try:
        checks = evaluate(a.repo, idea, integrity, a.no_pictures_reason)
    except (OSError, ValueError) as e:
        print(f"graduate_if_clean: {e}")
        return 2
    for c in checks:
        print(c.line())
    if not is_clean(checks):
        print("NOT CLEAN: park for the owner")
        return 4
    if not a.apply:
        print("CLEAN (not applied: run with --apply to graduate)")
        return 0
    if any(c.override for c in checks):
        pictures.record_override(a.repo, idea, "full", a.no_pictures_reason)
    verdict = load_json(a.repo / "playground" / "_output" / idea / "full" / "verdict.json") or {}
    evidence = one_line(f"full run {verdict.get('verdict')} {verdict.get('passed')}/{verdict.get('total')}: "
                        f"{verdict.get('detail')}")
    rc = graduate(a.repo, idea, evidence)
    if rc != 0:
        print(f"graduate_idea.py exit {rc}: {idea} is not graduated")
        return 2
    print(f"CLEAN and GRADUATED: {idea} (the catalog 'graduated' field and the docs are the main session's step)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
